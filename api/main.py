"""FastAPI backend + static prototype UI.

    uvicorn api.main:app --reload --port 8000     ->  http://localhost:8000
"""
from __future__ import annotations

import json
import logging
import os
from functools import lru_cache

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pymongo.errors import PyMongoError

from config import PROCESSED_DIR, ROOT
from core.calc import SYSTEM_LABELS, SYSTEMS, Calculator
from core.analysis import Analyzer
from core.search import SearchService, occurrences, verse
from core.significance import SignificanceService
from core.textnorm import detect_language
from db import ALPHABET, LOGS, SIGNIFICANCE, WORDS, get_db

log = logging.getLogger("api")
app = FastAPI(title="Ancient Word Research API", version="0.1.0")
# Read-only API: allow the GitHub Pages front end (or any origin listed in CORS_ORIGINS) to call it.
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",")],
                   allow_methods=["GET"], allow_headers=["*"])


@lru_cache(maxsize=1)
def calculator() -> Calculator:
    rows = list(get_db()[ALPHABET].find({}))
    if not rows:
        raise RuntimeError("alphabet_numerical_values is empty: run `python -m ingest load alphabets`")
    return Calculator(rows)


def reset_caches() -> None:
    calculator.cache_clear()


@app.exception_handler(PyMongoError)
async def db_unavailable(_, exc: PyMongoError):
    log.error("Database error: %s", str(exc)[:300])
    get_db.cache_clear()
    calculator.cache_clear()
    analyzer.cache_clear()
    msg = str(exc)
    if "resolution lifetime expired" in msg or "DNS" in msg:
        hint = ("Your network's DNS could not resolve the Atlas SRV record. Set MONGODB_HOSTS and "
                "MONGODB_REPLICA_SET in .env (see .env.example) or switch DNS to 1.1.1.1 / 8.8.8.8.")
    elif "SSL handshake failed" in msg or "TLSV1_ALERT" in msg:
        hint = "Atlas refused the connection: add this machine's IP address in Atlas → Network Access."
    elif "quota" in msg:
        hint = "The Atlas storage quota is full; reads still work, writes are blocked."
    else:
        hint = "The database could not be reached. Check .env and Atlas → Network Access."
    return JSONResponse(status_code=503, content={"error": "database_unavailable", "detail": hint})


@app.exception_handler(Exception)
async def unhandled(_, exc: Exception):  # pragma: no cover - safety net
    log.exception("Unhandled error")
    return JSONResponse(status_code=500, content={"error": type(exc).__name__, "detail": str(exc)[:300]})


@app.get("/api/health")
def health():
    db = get_db()
    return {"ok": True, "collections": {c: db[c].estimated_document_count()
                                         for c in (WORDS, ALPHABET, SIGNIFICANCE, "word_forms", "bible_verses")}}


@app.get("/api/search")
def search(q: str = Query(..., min_length=1, max_length=80), lang: str = "auto", system: str | None = None):
    svc = SearchService(get_db(), calculator())
    return svc.search(q, None if lang == "auto" else lang, system_hbo=system)


@lru_cache(maxsize=1)
def analyzer() -> Analyzer:
    return Analyzer(get_db(), calculator())


@app.get("/api/analyze")
def analyze(q: str = Query("", max_length=80), lang: str = "auto", strongs: str | None = Query(None, max_length=8)):
    """One search -> meaning, gematria, same-value words, three tests, documented significance, explanation."""
    if not q and not strongs:
        raise HTTPException(400, "Give q (a word) or strongs (e.g. H1471)")
    return json.loads(json.dumps(analyzer().analyze(q.strip(), None if lang == "auto" else lang, strongs),
                                 default=str))


@app.get("/api/dispensations")
def dispensations():
    """The dispensation boundary table (Companion Bible App. 195/198)."""
    return analyzer().disp.boundary_table()


@app.get("/api/dispensation/{strongs}")
def dispensation_profile(strongs: str, chapters: int = Query(20, le=200)):
    """Counts of one Strong's number by dispensation, section, book and chapter, with significance."""
    p = analyzer().disp.profile(strongs.upper(), chapter_limit=chapters)
    if not p:
        raise HTTPException(404, "No occurrences for that Strong's number")
    return json.loads(json.dumps(p, default=str))


@app.get("/api/calculate")
def calculate(word: str = Query(..., min_length=1, max_length=80), lang: str = "auto", system: str | None = None):
    lg = detect_language(word) if lang == "auto" else lang
    if lg not in SYSTEMS:
        raise HTTPException(400, "Numerical values are defined only for Hebrew and Greek text.")
    c = calculator()
    try:
        return {"result": c.calculate(word, lg, system).to_dict(), "all_systems": c.all_systems(word, lg)}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/number/{n}")
def number(n: int, full: bool = False, candidates: bool = True):
    if n < 1 or n > 10_000_000:
        raise HTTPException(400, "Number out of range")
    return SignificanceService(get_db()).lookup(n, include_blocks=full, include_candidates=candidates)


@app.get("/api/occurrences/{strongs}")
def get_occurrences(strongs: str, skip: int = 0, limit: int = Query(50, le=500)):
    return json.loads(json.dumps(occurrences(get_db(), strongs, skip, limit), default=str))


@app.get("/api/verse/{ref}")
def get_verse(ref: str):
    v = verse(get_db(), ref)
    if not v:
        raise HTTPException(404, "Verse not found")
    return json.loads(json.dumps(v, default=str))


@app.get("/api/word/{word_id:path}")
def word(word_id: str):
    d = get_db()[WORDS].find_one({"_id": word_id}, {"content_hash": 0})
    if not d:
        raise HTTPException(404, "Not found")
    return json.loads(json.dumps(d, default=str))


@app.get("/api/alphabet")
def alphabet(lang: str = "hbo", system: str | None = None):
    system = system or SYSTEMS.get(lang, [None])[0]
    rows = list(get_db()[ALPHABET].find({"language": lang, "system": system}, {"content_hash": 0, "ingested_at": 0})
                .sort([("value", 1), ("is_final_form", 1)]))
    return {"language": lang, "system": system, "system_label": SYSTEM_LABELS.get(system), "rows": rows,
            "systems": [{"id": s, "label": SYSTEM_LABELS[s]} for s in SYSTEMS.get(lang, [])]}


@app.get("/api/sources")
def sources():
    out = []
    for p in sorted(PROCESSED_DIR.glob("*.manifest.json")):
        m = json.loads(p.read_text(encoding="utf-8"))
        last = get_db()[LOGS].find_one({"source": m["source"]}, {"errors": 0}, sort=[("started_at", -1)])
        out.append({"source": m["source"], "info": m["source_info"], "version": m["source_version"],
                    "extracted_at": m["extracted_at"], "counts": m["counts"], "warnings": m["warning_count"],
                    "last_load": json.loads(json.dumps(last, default=str)) if last else None})
    return out


WEB = ROOT / "web"
app.mount("/static", StaticFiles(directory=WEB), name="static")      # old links keep working
app.mount("/", StaticFiles(directory=WEB, html=True), name="web")    # index.html, app.js, styles.css, config.js
