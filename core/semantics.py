"""Lightweight semantic relatedness between lexicon entries (no embeddings, no model download).

Each Hebrew/Greek word is described by the English text of its dictionary entries
(Strong's definition + KJV renderings + STEPBible brief-lexicon gloss and meaning).
Relatedness = TF-IDF cosine similarity of those descriptions, combined with contextual
evidence (verses in which both words occur) and shared English renderings.
IDF weights are pre-computed at ingestion (collection term_stats).
"""
from __future__ import annotations

import math
import re
from collections import Counter

from core.textnorm import english_stem

STOP = set("""a an the and or of to in on at by for from with as is are was were be been being it its this that these
those which who whom whose what when where how why not no nor but if then than so such also very more most less least
one any all each every some many much other another same own up down out over under into upon about against between
through during before after above below again further once here there his her their our your my me him them us we you
he she they i used use usage etc ie eg especially figuratively literally properly apparently probably perhaps
compare see also from variation intensive kind sort thing something make made making cause causing word words
plural singular masculine feminine noun verb adjective adverb participle root primitive same meaning sense
denominative abstract concrete idiom by implication extension apparently akin hence fig usually often generally
chiefly specifically origin uncertain foreign name names named place places palestine israelite israelites israel
descendant descendants several person persons two three four given called applied means mean ed comp""".split())
WORD = re.compile(r"[a-z]{3,}")


def tokens(text: str) -> list[str]:
    text = re.sub(r"\b[HG]\d+[A-Za-z]?\b", " ", text or "")          # Strong's cross-references
    return [english_stem(w) for w in WORD.findall(text.lower()) if w not in STOP]


def describe(strongs_doc: dict, brief: dict | None = None) -> str:
    """English description of a lexeme from its Strong's record and (optional) STEPBible brief entry."""
    sense = (strongs_doc.get("senses") or [{}])[0]
    parts = [sense.get("definition") or "", " ".join(strongs_doc.get("english_terms") or [])]
    if brief:
        bs = (brief.get("senses") or [{}])[0]
        parts += [bs.get("gloss") or "", (bs.get("definition") or "")[:600]]
    return " ".join(parts)


def vector(text: str, idf: dict[str, float]) -> dict[str, float]:
    tf = Counter(tokens(text))
    v = {t: (1 + math.log(c)) * idf.get(t, 0.0) for t, c in tf.items() if idf.get(t, 0.0) > 0}
    norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
    return {t: x / norm for t, x in v.items()}


def cosine(a: dict[str, float], b: dict[str, float]) -> tuple[float, list[str]]:
    shared = set(a) & set(b)
    score = sum(a[t] * b[t] for t in shared)
    top = sorted(shared, key=lambda t: -(a[t] * b[t]))[:6]
    return score, top


def relation_label(score: float) -> str:
    if score >= 0.35:
        return "strong"
    if score >= 0.15:
        return "moderate"
    if score > 0.03:
        return "weak"
    return "none"
