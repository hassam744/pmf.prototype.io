"""Strong's Hebrew + Greek dictionaries (Open Scriptures JSON edition) -> word_knowledge_base.

Provides the Hebrew/Greek lexeme spine: original spelling, transliteration, Strong's
definition and the KJV renderings, which supply the English <-> original mapping.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import httpx

from config import RAW_DIR
from core.calc import DEFAULT_SYSTEM, SYSTEMS, Calculator, alphabet_rows_from_csv
from core.textnorm import (english_key, english_stem, greek_letters, hebrew_letters, lemma_key,
                           translit_key)
from ingest.alphabets import CSV as ALPHABET_CSV
from ingest.common import SOURCES, JsonlWriter, file_sha256

FILES = {
    "hbo": ("hebrew/strongs-hebrew-dictionary.js", "strongs-hebrew-dictionary.js"),
    "grc": ("greek/strongs-greek-dictionary.js", "strongs-greek-dictionary.js"),
}
RAW = "https://raw.githubusercontent.com/openscriptures/strongs/master/"
STOP = {"a", "an", "the", "of", "to", "be", "x", "idiom", "and", "or", "in", "with", "by", "for", "at", "on",
        "as", "that", "it", "is", "not", "no", "so", "from"}


def fetch(dest: Path) -> dict[str, Path]:
    dest.mkdir(parents=True, exist_ok=True)
    out = {}
    for lang, (remote, local) in FILES.items():
        p = dest / local
        if not p.exists():
            r = httpx.get(RAW + remote, timeout=60, follow_redirects=True)
            r.raise_for_status()
            p.write_bytes(r.content)
        out[lang] = p
    return out


def parse_js(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    start = text.index("{", text.index("= {") )
    end = text.rindex("}") + 1
    return json.loads(text[start:end])


def kjv_terms(kjv_def: str) -> list[str]:
    """Turn a KJV-usage string into clean English rendering terms.

    '(be-) love(-d, -ly, -r), like, friend.' -> ['love', 'like', 'friend']
    """
    if not kjv_def:
        return []
    s = re.sub(r"\[[^\]]*\]", " ", kjv_def)          # [idiom], [phrase]
    s = re.sub(r"Compare .*$", " ", s)                  # trailing cross references
    s = re.sub(r"\([^)]*\)", " ", s)                    # inflection hints (-ed), (be-)
    s = re.sub(r"\b[A-Z]\d+\b", " ", s)                 # stray Strong's numbers
    s = s.replace("+", " ").replace("×", " ")
    terms = []
    for part in re.split(r"[,;.:]", s):
        t = english_key(part)
        t = re.sub(r"^x\s+", "", t)
        t = re.sub(r"\s+", " ", t).strip(" -'")
        if not t or len(t) < 2 or t in STOP or len(t.split()) > 4:
            continue
        if t not in terms:
            terms.append(t)
    return terms


def extract() -> dict:
    files = fetch(RAW_DIR / "strongs")
    calc = Calculator(alphabet_rows_from_csv(ALPHABET_CSV))
    w = JsonlWriter("strongs")
    info = SOURCES["strongs"]
    for lang, path in files.items():
        data = parse_js(path)
        for num, e in data.items():
            lemma = (e.get("lemma") or "").strip()
            if not lemma:
                w.warn(num, "parse", "empty lemma")
                continue
            letters = hebrew_letters(lemma) if lang == "hbo" else greek_letters(lemma)
            translit = e.get("xlit") or e.get("translit") or ""
            terms = kjv_terms(e.get("kjv_def", ""))
            # Rank renderings that also occur in Strong's own definition first (e.g. 'peace' for H7965),
            # keeping the rest in Strong's order. 'primary_terms' drive translation mapping.
            sdef = english_key(e.get("strongs_def") or "")
            def_pos = {t: sdef.find(t) for t in terms if re.search(rf"\b{re.escape(t)}\b", sdef)}
            primary = sorted(def_pos, key=def_pos.get)
            terms = primary + [t for t in terms if t not in def_pos]
            c = calc.calculate(lemma, lang)
            calc_doc = {"system": c.system, "total": c.total, "complete": c.complete, "flags": c.flags}
            if lang == "hbo":
                alt = calc.calculate(lemma, lang, "bullinger_1894_finals")
                if alt.total != c.total:
                    calc_doc["alternatives"] = [{"system": alt.system, "total": alt.total}]
            if not c.complete:
                w.warn(num, "calc", f"incomplete calculation: {c.flags}")
            # Alternative methods, stored once so same-value matching is an indexed lookup
            calc_alt = {}
            for system, key in (("bullinger_1894_finals", "gadol"), ("hebrew_ordinal", "ordinal"),
                                ("mispar_katan", "katan"), ("greek_ordinal", "ordinal")):
                if system in SYSTEMS[lang]:
                    calc_alt[key] = calc.calculate(lemma, lang, system).total
            deriv = e.get("derivation") or ""
            doc = {
                "_id": f"strongs:{num}",
                "record_type": "lexicon_entry",
                "language": lang,
                "is_aramaic": lang == "hbo" and "(Aramaic)" in deriv,
                "lemma": lemma,
                "lemma_letters": letters,
                "lemma_key": lemma_key(lemma, lang),
                "transliteration": translit,
                "transliteration_key": translit_key(translit),
                "pronunciation": e.get("pron"),
                "strongs": num,
                "headword": None,
                "english_terms": terms,
                "english_terms_norm": terms,
                "primary_terms": primary[:3] or terms[:2],
                "english_terms_stem": sorted({english_stem(t) for t in terms if " " not in t}),
                "senses": [{
                    "label": num,
                    "definition": (e.get("strongs_def") or "").strip(),
                    "explanation": deriv.strip(),
                    "kjv_renderings": (e.get("kjv_def") or "").strip(),
                    "references": [],
                }],
                "characters": list(letters),
                "calc": calc_doc,
                "calc_alt": calc_alt,
                "source": {"key": "strongs", "name": info["name"], "url": info["url"],
                           "entry_label": num, "license": info["license"], "page": None},
                "status": "verified",
            }
            w.write("word_knowledge_base", doc)
    version = "; ".join(f"{p.name} sha256:{file_sha256(p)[:16]}" for p in files.values())
    return w.close(source_version=version)
