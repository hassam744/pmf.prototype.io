"""Multilingual word search and translation mapping (reads MongoDB only)."""
from __future__ import annotations

from collections import OrderedDict

from pymongo.database import Database

from core.calc import Calculator
from core.textnorm import detect_language, english_key, english_stem, english_variants, lemma_key, translit_key
from db import FORMS, VERSES, WORDS

PROJECTION = {"content_hash": 0, "ingest_run_id": 0, "ingested_at": 0}
MAX_GROUPS = 60
LANG_NAMES = {"en": "English", "hbo": "Hebrew", "grc": "Greek"}


def _public(doc: dict) -> dict:
    return {
        "id": doc["_id"],
        "record_type": doc.get("record_type"),
        "headword": doc.get("headword"),
        "entry_label": doc.get("entry_label") or doc.get("source", {}).get("entry_label"),
        "part_of_speech": doc.get("part_of_speech"),
        "english_terms": doc.get("english_terms", []),
        "senses": doc.get("senses", []),
        "greek_as_printed_ocr": doc.get("greek_as_printed_ocr"),
        "lemma_provenance": doc.get("lemma_provenance"),
        "status": doc.get("status"),
        "source": doc.get("source", {}),
    }


def _group_key(doc: dict) -> tuple:
    if doc.get("strongs"):
        return (doc["language"], "strongs", doc["strongs"])
    if doc.get("lemma_key"):
        return (doc["language"], "lemma", doc["lemma_key"])
    return (doc["language"], "id", doc["_id"])


def _relevance(doc: dict, term: str | None) -> int:
    if term is None:
        return 0
    terms = doc.get("english_terms_norm") or []
    pos = terms.index(term) if term in terms else 50
    if term in (doc.get("primary_terms") or []):
        pos -= 20
    bonus = 0 if doc.get("source", {}).get("key") in ("vines", "critical_lexicon") else 5
    return pos + bonus


class SearchService:
    def __init__(self, db: Database, calculator: Calculator):
        self.db = db
        self.calc = calculator

    # -- lookups ---------------------------------------------------------------------------
    def _by_english(self, key: str, languages: list[str] | None = None) -> tuple[list[dict], str]:
        q: dict = {"english_terms_norm": key}
        if languages:
            q["language"] = {"$in": languages}
        docs = list(self.db[WORDS].find(q, PROJECTION).limit(1500))
        if docs:
            return docs, "exact"
        variants = english_variants(key)
        q2 = {"english_terms_norm": {"$in": variants}} if variants else {"english_terms_stem": english_stem(key)}
        if languages:
            q2["language"] = {"$in": languages}
        docs = list(self.db[WORDS].find(q2, PROJECTION).limit(1500))
        return docs, "stem" if docs else "none"

    def _by_original(self, text: str, lang: str) -> list[dict]:
        return list(self.db[WORDS].find({"language": lang, "lemma_key": lemma_key(text, lang)}, PROJECTION).limit(500))

    def _by_inflected_form(self, text: str, lang: str) -> tuple[list[dict], dict | None]:
        """Word as written in a verse (prefixes / inflection) -> its dictionary entries via Strong's."""
        key = lemma_key(text, lang)
        forms = list(self.db[FORMS].find({"language": lang, "key": key},
                                          {"strongs": 1, "refs": {"$slice": 1}, "form": 1, "english": 1, "count": 1})
                     .sort("count", -1).limit(50))
        strongs = list(dict.fromkeys(f["strongs"] for f in forms if f.get("strongs")))
        if not strongs:
            return [], None
        docs = list(self.db[WORDS].find({"strongs": {"$in": strongs[:5]}}, PROJECTION).limit(300))
        top = forms[0]
        info = {"form": text, "occurrences": sum(f.get("count", 0) for f in forms),
                "example_ref": (top.get("refs") or [""])[0], "example_text": top["form"],
                "example_english": (top.get("english") or [""])[0], "strongs": strongs[:5]}
        return docs, info

    def _by_translit(self, text: str) -> list[dict]:
        k = translit_key(text)
        if len(k) < 2:
            return []
        return list(self.db[WORDS].find({"transliteration_key": k}, PROJECTION).limit(200))

    # -- main entry ------------------------------------------------------------------------
    def search(self, q: str, lang: str | None = None, system_hbo: str | None = None) -> dict:
        q = (q or "").strip()
        detected = detect_language(q)
        lang = lang if lang in ("en", "hbo", "grc") else detected
        result: dict = {"query": q, "detected_language": detected, "language": lang,
                        "language_name": LANG_NAMES.get(lang, "Unknown"), "notices": [],
                        "english_terms": [], "groups": [], "found": False}
        if not q or lang not in LANG_NAMES:
            result["notices"].append("Enter an English, Hebrew or Greek word.")
            return result

        hits: list[tuple[dict, str, str | None]] = []  # (doc, match, via_term)
        if lang == "en":
            key = english_key(q)
            docs, kind = self._by_english(key)
            hits += [(d, "direct" if kind == "exact" else "direct_stem", key) for d in docs]
            if not docs:
                tdocs = self._by_translit(q)
                if tdocs:
                    result["suggestion"] = {
                        "message": f"No English entry for “{q}”. Did you mean the transliterated "
                                   f"{LANG_NAMES[tdocs[0]['language']]} word “{tdocs[0].get('transliteration')}”?",
                        "language": tdocs[0]["language"], "lemma": tdocs[0].get("lemma")}
            result["english_terms"] = [key]
        else:
            docs = self._by_original(q, lang)
            if not docs:
                docs, info = self._by_inflected_form(q, lang)
                if info:
                    result["inflected_form"] = info
                    result["notices"].append(
                        f"“{q}” is an inflected form found {info['occurrences']} time(s) in the Bible "
                        f"(e.g. {info['example_ref']}); showing its dictionary entr{'y' if len(info['strongs']) == 1 else 'ies'} "
                        f"({', '.join(info['strongs'])}).")
            hits += [(d, "direct", None) for d in docs]
            # Translation mapping: English renderings of the direct hits -> other words, one hop only
            terms: list[str] = []
            for d in docs:
                for t in (d.get("primary_terms") or (d.get("english_terms_norm") or [])[:2]):
                    if t not in terms:
                        terms.append(t)
            all_terms = []
            for d in docs:
                for t in d.get("english_terms_norm") or []:
                    if t not in all_terms:
                        all_terms.append(t)
            result["english_terms"] = terms
            result["other_english_renderings"] = [t for t in all_terms if t not in terms][:30]
            seen = {d["_id"] for d in docs}
            for t in terms[:4]:
                linked, _ = self._by_english(t)
                for d in linked:
                    if d["_id"] not in seen:
                        seen.add(d["_id"])
                        hits.append((d, "linked_via_english", t))

        groups: "OrderedDict[tuple, dict]" = OrderedDict()
        for d, match, via in hits:
            k = _group_key(d)
            g = groups.get(k)
            if g is None:
                g = groups[k] = {
                    "key": ":".join(k), "language": d["language"], "language_name": LANG_NAMES[d["language"]],
                    "strongs": d.get("strongs"), "lemma": None, "transliteration": None,
                    "match": match, "via_english": via if match == "linked_via_english" else None,
                    "relevance": 10_000, "entries": [], "english_terms": [],
                }
            if d.get("lemma") and (g["lemma"] is None or d.get("source", {}).get("key") == "strongs"):
                g["lemma"] = d["lemma"]
            if d.get("transliteration") and (g["transliteration"] is None or d["source"].get("key") == "strongs"):
                g["transliteration"] = d["transliteration"]
            if match == "direct" or match == "direct_stem":
                g["match"] = match
                g["via_english"] = None
            g["relevance"] = min(g["relevance"], _relevance(d, via or (result["english_terms"] or [None])[0]))
            g["entries"].append(_public(d))
            for t in d.get("english_terms", []):
                if t not in g["english_terms"]:
                    g["english_terms"].append(t)

        ordered = sorted(groups.values(), key=lambda g: (g["match"] == "linked_via_english", g["relevance"],
                                                         -len(g["entries"])))
        if len(ordered) > MAX_GROUPS:
            result["notices"].append(f"{len(ordered)} matching words; showing the {MAX_GROUPS} most relevant.")
            ordered = ordered[:MAX_GROUPS]
        for g in ordered:
            src_order = {"strongs": 0, "tbesh": 1, "tbesg": 1, "vines": 2, "critical_lexicon": 3, "tflsj": 4,
                         "tflsj_extra": 4}
            g["entries"].sort(key=lambda e: src_order.get(e["source"].get("key"), 9))
            if g["lemma"]:
                default = self.calc.calculate(g["lemma"], g["language"])
                g["calculation"] = default.to_dict()
                if g["language"] == "hbo":
                    g["calculation_alternatives"] = [
                        self.calc.calculate(g["lemma"], "hbo", s).to_dict()
                        for s in ("bullinger_1894_finals", "hebrew_ordinal")]
                    if system_hbo and system_hbo != default.system:
                        g["calculation"] = self.calc.calculate(g["lemma"], "hbo", system_hbo).to_dict()
                else:
                    g["calculation_alternatives"] = [self.calc.calculate(g["lemma"], "grc", "greek_ordinal").to_dict()]
            else:
                g["calculation"] = None
                g["calculation_note"] = ("No verified original-language spelling for this entry "
                                         "(OCR could not be matched), so no value is calculated.")
            g.pop("relevance", None)
            g["bible_occurrences"] = 0
        # Bible occurrence counts for all cards in ONE query (was one round-trip per card)
        wanted = [g["strongs"] for g in ordered if g.get("strongs")]
        if wanted:
            counts = {r["_id"]: r["n"] for r in self.db[FORMS].aggregate([
                {"$match": {"strongs": {"$in": wanted}}}, {"$group": {"_id": "$strongs", "n": {"$sum": "$count"}}}])}
            for g in ordered:
                g["bible_occurrences"] = counts.get(g.get("strongs"), 0)
        result["groups"] = ordered
        result["found"] = bool(ordered)
        result["counts"] = {
            "hebrew": sum(g["language"] == "hbo" for g in ordered),
            "greek": sum(g["language"] == "grc" for g in ordered),
            "direct": sum(g["match"] != "linked_via_english" for g in ordered),
            "linked": sum(g["match"] == "linked_via_english" for g in ordered),
        }
        if not ordered:
            result["notices"].append("No entry found in the knowledge base. Nothing is guessed or generated.")
            near = []
            if lang == "en":
                try:
                    near = list(self.db[WORDS].find({"$text": {"$search": q}},
                                                    {"english_terms": 1, "lemma": 1}).limit(8))
                except Exception:  # text index missing (e.g. mongomock): skip suggestions
                    near = []
            result["did_you_mean"] = sorted({t for d in near for t in d.get("english_terms", [])[:2]})[:10]
        return result


def occurrences(db: Database, strongs: str, skip: int = 0, limit: int = 50) -> dict:
    """All verses where a Strong's number occurs, with the written form and its value (from word_forms)."""
    forms = list(db[FORMS].find({"strongs": strongs}, {"content_hash": 0, "ingest_run_id": 0, "ingested_at": 0}))
    rows = []
    for f in forms:
        for ref in f.get("refs", []):
            rows.append({"ref": ref, "text": f["form"], "transliteration": f.get("transliteration"),
                         "english": ", ".join(f.get("english", [])[:2]), "grammar": ", ".join(f.get("grammar", [])[:2]),
                         "calc": f.get("calc"), "language": f["language"]})
    order = {v["_id"]: v["order"] for v in db[VERSES].find({"_id": {"$in": list({r["ref"] for r in rows})}},
                                                           {"order": 1})}
    rows.sort(key=lambda r: order.get(r["ref"], 0))
    total_words = sum(f.get("count", 0) for f in forms)
    return {"strongs": strongs, "total": len(rows), "total_words": total_words, "skip": skip, "limit": limit,
            "rows": rows[skip: skip + limit],
            "forms": [{"text": f["form"], "count": f.get("count", 0), "total": (f.get("calc") or {}).get("total")}
                      for f in sorted(forms, key=lambda f: -f.get("count", 0))[:25]],
            "source": {"name": "STEPBible TAHOT/TAGNT tagged text", "url": "https://github.com/STEPBible/STEPBible-Data",
                       "license": "CC BY 4.0 – STEPBible.org / Tyndale House"}}


def verse(db: Database, ref: str) -> dict | None:
    return db[VERSES].find_one({"_id": ref}, {"content_hash": 0, "ingest_run_id": 0, "ingested_at": 0})
