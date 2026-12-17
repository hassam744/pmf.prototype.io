"""IDF weights for semantic relatedness (core.semantics) -> term_stats.

Built from the English descriptions of every Strong's entry (+ STEPBible brief lexicon),
per language. Small: one document per language (~0.3 MB each).
"""
from __future__ import annotations

import json
import math
from collections import Counter

from config import PROCESSED_DIR
from core.semantics import describe, tokens
from ingest.common import JsonlWriter


def _load(name: str) -> list[dict]:
    out = []
    with open(PROCESSED_DIR / f"{name}.jsonl", encoding="utf-8") as f:
        for line in f:
            out.append(json.loads(line)["doc"])
    return out


def extract() -> dict:
    strongs = [d for d in _load("strongs.jsonl".replace(".jsonl", ""))]
    briefs = {}
    for d in _load("stepbible_lexicons"):
        if d["source"]["key"] in ("tbesh", "tbesg") and d.get("strongs") and d["strongs"] not in briefs:
            briefs[d["strongs"]] = d
    w = JsonlWriter("semantic")
    for lang in ("hbo", "grc"):
        docs = [d for d in strongs if d["language"] == lang]
        df: Counter = Counter()
        for d in docs:
            df.update(set(tokens(describe(d, briefs.get(d["strongs"])))))
        n = len(docs)
        idf = {t: round(math.log((n + 1) / (c + 1)) + 1, 4) for t, c in df.items() if c >= 1}
        w.write("term_stats", {"_id": f"idf:{lang}", "language": lang, "documents": n, "terms": len(idf), "idf": idf,
                               "source": {"key": "semantic", "name": "IDF over Strong's + STEPBible brief lexicon"}})
    return w.close(source_version="computed from processed strongs + stepbible_lexicons")
