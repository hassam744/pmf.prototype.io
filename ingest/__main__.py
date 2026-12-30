"""Ingestion CLI.

    python -m ingest extract [alphabets|strongs|vines|critical_lexicon|bullinger_nis|all]
    python -m ingest crawl-vines            # fetch Vine's pages into data/raw/vines (slow, polite)
    python -m ingest load [source ...|all] [--prune]
    python -m ingest indexes
    python -m ingest status
    python -m ingest validate               # sample documents back from Atlas
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import warnings

warnings.filterwarnings("ignore", category=FutureWarning)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

EXTRACT_ORDER = ["alphabets", "strongs", "stepbible_lexicons", "vines", "critical_lexicon", "bullinger_nis",
                 "palmoni", "semantic", "stepbible_forms", "stepbible_occurrences"]
EXTRACTORS = {"stepbible_lexicons": ("ingest.stepbible", "extract_lexicons"),
              "stepbible_bible": ("ingest.stepbible", "extract_bible"),          # per-word layout (needs >512 MB)
              "stepbible_forms": ("ingest.stepbible", "extract_bible_compact"),
              "stepbible_occurrences": ("ingest.occurrences", "extract")}  # compact layout (default)


def run_extract(names: list[str]) -> None:
    import importlib

    for n in names:
        modname, fn = EXTRACTORS.get(n, (f"ingest.{n}", "extract"))
        m = getattr(importlib.import_module(modname), fn)()
        print(f"[extract] {n}: {m['counts']} warnings={m['warning_count']}", flush=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m ingest")
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract")
    e.add_argument("sources", nargs="*", default=["all"])
    sub.add_parser("crawl-vines")
    l = sub.add_parser("load")
    l.add_argument("sources", nargs="*", default=["all"])
    l.add_argument("--prune", action="store_true", help="delete records no longer produced by the extractor")
    sub.add_parser("indexes")
    sub.add_parser("status")
    sub.add_parser("validate")
    a = ap.parse_args(argv)

    if a.cmd == "extract":
        names = EXTRACT_ORDER if a.sources == ["all"] else a.sources
        run_extract(names)
        return 0
    if a.cmd == "crawl-vines":
        from ingest import vines_crawl
        sys.argv = ["vines_crawl"]
        vines_crawl.main()
        return 0

    from db import ALPHABET, FORMS, LEXOCC, LOGS, OCCURRENCES, SIGNIFICANCE, VERSES, WORDS, ensure_indexes, get_db

    db = get_db()
    if a.cmd == "indexes":
        print("\n".join(ensure_indexes(db)))
    elif a.cmd == "load":
        from ingest.loader import load_all
        srcs = None if a.sources == ["all"] else a.sources
        results = load_all(db, srcs, prune=a.prune)
        failed = [r for r in results if r["status"] in ("failed", "completed_with_errors")]
        return 1 if failed else 0
    elif a.cmd == "status":
        total = 0
        for coll in (WORDS, ALPHABET, SIGNIFICANCE, FORMS, VERSES, LEXOCC, "term_stats", LOGS):
            try:
                st = db.command("collStats", coll)
                size, idx = st.get("size", 0), st.get("totalIndexSize", 0)
            except Exception:
                size = idx = 0
            total += size + idx
            print(f"{coll}: {db[coll].estimated_document_count():,} documents, "
                  f"data {size / 1e6:,.1f} MB + indexes {idx / 1e6:,.1f} MB")
        print(f"TOTAL (uncompressed data + indexes): {total / 1e6:,.1f} MB")
        if WORDS in db.list_collection_names():
            print("word_knowledge_base by source:")
            for row in db[WORDS].aggregate([{"$group": {"_id": "$source.key", "n": {"$sum": 1}}},
                                            {"$sort": {"n": -1}}]):
                print(f"  {row['_id']}: {row['n']:,}")
        for s in EXTRACT_ORDER:
            last = db[LOGS].find_one({"source": s}, sort=[("started_at", -1)])
            if last:
                print(f"  last {s}: {last['status']} at {last['started_at']} {last['counts']}")
    elif a.cmd == "validate":
        checks = [
            (WORDS, {"strongs": "H157"}), (WORDS, {"strongs": "G25", "source.key": "vines"}),
            (WORDS, {"source.key": "critical_lexicon", "headword": "LOVE"}),
            (ALPHABET, {"_id": "hbo:ם:bullinger_1894_finals"}), (SIGNIFICANCE, {"number": 14}),
        ]
        for coll, q in checks:
            d = db[coll].find_one(q, {"_id": 1, "lemma": 1, "headword": 1, "value": 1, "title": 1, "calc.total": 1,
                                      "source.name": 1})
            print(f"{coll} {q} -> {json.dumps(d, ensure_ascii=False, default=str) if d else 'NOT FOUND'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
