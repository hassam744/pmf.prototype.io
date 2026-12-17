"""Load processed JSONL into MongoDB Atlas: streaming, idempotent upserts + ingestion_logs.

- _id is deterministic, so re-running never duplicates.
- Records whose content_hash is unchanged are skipped ('unchanged'), so an interrupted
  load can simply be run again and continues where it stopped.
- Into an empty collection, documents are bulk-inserted (fast path).
- Write errors are summarised (code + message + a few _ids), never dumped in full.
- Records of a source no longer produced by the extractor are counted as 'stale'
  and deleted only with --prune.
"""
from __future__ import annotations

import json
import logging
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone

from pymongo import InsertOne, ReplaceOne
from pymongo.database import Database
from pymongo.errors import BulkWriteError

from config import PROCESSED_DIR, ROOT
from db import LOGS, ensure_indexes

log = logging.getLogger(__name__)
ORDER = ["alphabets", "strongs", "stepbible_lexicons", "vines", "critical_lexicon", "bullinger_nis", "palmoni",
         "semantic", "stepbible_forms"]
BATCH = int(__import__("os").getenv("INGEST_BATCH", "2000"))


def _word_source_keys(source: str) -> list[str]:
    if source == "stepbible_lexicons":
        return ["tbesh", "tbesg", "tflsj", "tflsj_extra"]
    return [source]


SOURCE_QUERY = {
    "word_knowledge_base": lambda s: {"source.key": {"$in": _word_source_keys(s)}},
    "alphabet_numerical_values": lambda s: {"source.key": s},
    "numerical_significance": lambda s: {"source.key": s},
    "word_occurrences": lambda s: {},
    "word_forms": lambda s: {},
    "term_stats": lambda s: {"source.key": s},
    "bible_verses": lambda s: {},
}


def code_version() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                                       stderr=subprocess.DEVNULL).decode().strip()
    except Exception:
        return "no-git"


class _Errors:
    def __init__(self):
        self.by_code: Counter = Counter()
        self.samples: list[dict] = []

    def add_bulk(self, e: BulkWriteError) -> int:
        n = 0
        for we in e.details.get("writeErrors", []):
            n += 1
            key = f"{we.get('code')}: {str(we.get('errmsg'))[:160]}"
            self.by_code[key] += 1
            if len(self.samples) < 20:
                op = we.get("op") or {}
                _id = op.get("_id") or (op.get("q") or {}).get("_id")
                self.samples.append({"key": str(_id), "stage": "load", "message": key})
        return n

    def summary(self) -> list[dict]:
        return [{"key": None, "stage": "load", "message": f"{c}x {k}"} for k, c in self.by_code.most_common(10)] \
            + self.samples


def _write(c, ops, errors: _Errors, counts: dict) -> None:
    if not ops:
        return
    try:
        c.bulk_write(ops, ordered=False)
    except BulkWriteError as e:
        failed = errors.add_bulk(e)
        counts["rejected"] += failed
    except TypeError:  # mongomock (tests) lacks newer pymongo bulk options
        for op in ops:
            doc = op._doc
            c.replace_one({"_id": doc["_id"]}, doc, upsert=True)


def load_source(db: Database, source: str, prune: bool = False, progress: bool = True) -> dict:
    path = PROCESSED_DIR / f"{source}.jsonl"
    manifest_path = PROCESSED_DIR / f"{source}.manifest.json"
    if not path.exists():
        raise FileNotFoundError(f"{path} not found; run: python -m ingest extract {source}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    started = datetime.now(timezone.utc)
    run_id = f"run_{started.strftime('%Y-%m-%dT%H:%M:%SZ')}_{source}"
    counts = {"extracted": 0, "inserted": 0, "updated": 0, "unchanged": 0, "rejected": 0, "needs_review": 0}
    db[LOGS].update_many({"source": source, "status": "running"},
                         {"$set": {"status": "interrupted", "note": "superseded by a later run of the same source"}})
    db[LOGS].insert_one({
        "_id": run_id, "source": source,
        "source_name": manifest.get("source_info", {}).get("name"),
        "source_type": manifest.get("source_info", {}).get("type"),
        "source_version": manifest.get("source_version"),
        "processed_file_sha256": manifest.get("file_sha256"),
        "started_at": started, "status": "running", "code_version": code_version(),
        "counts": counts, "extraction_warnings": manifest.get("warning_count", 0), "errors": [],
    })
    errors = _Errors()
    seen: dict[str, set] = {}
    empty: dict[str, bool] = {}
    status = "failed"
    t0 = time.time()
    batch: dict[str, list[dict]] = {}

    known: dict[str, dict] = {}   # collection -> {_id: content_hash}, fetched once (fast resume)

    def flush(coll: str) -> None:
        docs = batch.pop(coll, [])
        if not docs:
            return
        c = db[coll]
        if coll not in empty:
            empty[coll] = c.estimated_document_count() == 0
            if not empty[coll]:
                known[coll] = {e["_id"]: e.get("content_hash")
                               for e in c.find({}, {"content_hash": 1}).batch_size(20000)}
        existing = {} if empty[coll] else {d["_id"]: known[coll][d["_id"]] for d in docs if d["_id"] in known[coll]}
        ops = []
        for d in docs:
            if d["_id"] in existing and existing[d["_id"]] == d.get("content_hash"):
                counts["unchanged"] += 1
                continue
            d["ingest_run_id"] = run_id
            d["ingested_at"] = started
            if empty[coll]:
                ops.append(InsertOne(d))
                counts["inserted"] += 1
            else:
                ops.append(ReplaceOne({"_id": d["_id"]}, d, upsert=True))
                counts["updated" if d["_id"] in existing else "inserted"] += 1
        _write(c, ops, errors, counts)

    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                rec = json.loads(line)
                coll, d = rec["collection"], rec["doc"]
                counts["extracted"] += 1
                if d.get("status") == "needs_review":
                    counts["needs_review"] += 1
                seen.setdefault(coll, set()).add(d["_id"])
                batch.setdefault(coll, []).append(d)
                if len(batch[coll]) >= BATCH:
                    flush(coll)
                if progress and counts["extracted"] % 50000 == 0:
                    rate = counts["extracted"] / max(time.time() - t0, 0.01)
                    print(f"  {source}: {counts['extracted']:,} records ({rate:,.0f}/s)", file=sys.stderr, flush=True)
        for coll in list(batch):
            flush(coll)
        # Stale records of this source (not produced any more)
        for coll, ids in seen.items():
            q = SOURCE_QUERY.get(coll, lambda s: None)(source)
            if q is None:
                continue
            stale = [x["_id"] for x in db[coll].find(q, {"_id": 1}) if x["_id"] not in ids]
            if stale:
                counts["stale"] = counts.get("stale", 0) + len(stale)
                if prune:
                    db[coll].delete_many({"_id": {"$in": stale}})
                    counts["pruned"] = counts.get("pruned", 0) + len(stale)
        # The inserted/updated split assumed success; take rejected writes out of 'inserted'
        counts["inserted"] = max(counts["inserted"] - counts["rejected"], 0)
        status = "completed_with_errors" if counts["rejected"] else (
            "completed_with_warnings" if manifest.get("warning_count") else "completed")
    except Exception as e:  # noqa: BLE001 - recorded, then re-raised
        errors.samples.append({"key": None, "stage": "load", "message": f"{type(e).__name__}: {str(e)[:400]}"})
        raise
    finally:
        db[LOGS].update_one({"_id": run_id}, {"$set": {
            "status": status, "finished_at": datetime.now(timezone.utc), "counts": counts,
            "seconds": round(time.time() - t0, 1),
            "errors": errors.summary() + manifest.get("warnings", [])[:100]}})
    return {"run_id": run_id, "status": status, "counts": counts, "seconds": round(time.time() - t0, 1),
            "error_summary": [e["message"] for e in errors.summary()[:5]]}


def load_all(db: Database, sources: list[str] | None = None, prune: bool = False) -> list[dict]:
    print("Ensuring indexes ...", file=sys.stderr, flush=True)
    for line in ensure_indexes(db):
        print(f"  {line}", file=sys.stderr, flush=True)
    results = []
    for s in sources or ORDER:
        if (PROCESSED_DIR / f"{s}.jsonl").exists():
            print(f"Loading {s} ...", file=sys.stderr, flush=True)
            r = load_source(db, s, prune=prune)
            print(f"[load] {s}: {r['status']} in {r['seconds']}s {r['counts']}", flush=True)
            for m in r["error_summary"]:
                print(f"        ! {m}", flush=True)
            results.append(r)
        else:
            print(f"[load] {s}: skipped (no processed file)", flush=True)
            results.append({"run_id": None, "status": "skipped", "source": s})
    return results
