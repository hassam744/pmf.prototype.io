"""Vine's Expository Dictionary (studybible.info) cached HTML -> word_knowledge_base.

Vine's on this site gives only transliteration + Strong's number, so the Greek
spelling is taken from Strong's Greek by Strong's number (lemma_provenance records this).
Run ingest.vines_crawl first to fill data/raw/vines/.
"""
from __future__ import annotations

import html as htmlmod
import json
import re
from pathlib import Path

from config import PROCESSED_DIR, RAW_DIR
from core.calc import Calculator, alphabet_rows_from_csv
from core.textnorm import english_key, english_stem, greek_letters, lemma_key, translit_key
from ingest.alphabets import CSV as ALPHABET_CSV
from ingest.common import SOURCES, JsonlWriter

VINES_DIR = RAW_DIR / "vines"
BRACKET = re.compile(
    r'\[\s*([^,\]<]*?)\s*,\s*([^,\]<]*?)\s*,\s*(?:<a class="strongs"[^>]*>\s*([GH]\d+)\s*</a>|([^,\]]*?))\s*,'
    r'\s*(?:<i>)?([^<\]]*?)(?:</i>)?\s*\]'
)
REF = re.compile(r'<a class="reference"[^>]*title="([^"]+?) [A-Za-z0-9_-]+"[^>]*>')


def html_to_text(fragment: str) -> str:
    t = re.sub(r"<br\s*/?>", "\n", fragment)
    t = re.sub(r"<script.*?</script>", " ", t, flags=re.S)
    t = re.sub(r"<[^>]+>", "", t)
    t = htmlmod.unescape(t)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n\n", t)
    return t.strip()


def headword_terms(headword: str) -> list[str]:
    s = re.sub(r"\([^)]*\)", " ", headword)
    terms = []
    for part in re.split(r"[,;]", s):
        k = english_key(part)
        if k and k not in terms:
            terms.append(k)
    return terms


def load_strongs_greek() -> dict[str, dict]:
    path = PROCESSED_DIR / "strongs.jsonl"
    out = {}
    if path.exists():
        with open(path, encoding="utf-8") as f:
            for line in f:
                d = json.loads(line)["doc"]
                if d["language"] == "grc":
                    out[d["strongs"]] = d
    return out


def _skeleton(t: str) -> str:
    k = translit_key(t).replace("y", "u").replace("h", "")
    return k[:4]


def translit_compatible(vines_t: str, strongs_t: str) -> bool:
    """Loose check that Vine's transliteration and Strong's agree (u/y, breathing h differ)."""
    a, b = _skeleton(vines_t), _skeleton(strongs_t)
    return not a or not b or a[:3] == b[:3]


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]


def parse_page(raw: str) -> tuple[str, str, list[dict]]:
    m = re.search(r"<!-- source-url: (\S+) -->", raw)
    url = m.group(1) if m else ""
    i = raw.find('class="maintext"')
    j = raw.find('<div style="margin-top:2em;">', i)
    body = raw[i: j if j > 0 else len(raw)]
    hm = re.search(r"<h1>(.*?) - Vine's", body)
    headword = htmlmod.unescape(hm.group(1)).strip() if hm else ""
    matches = list(BRACKET.finditer(body))
    entries = []
    for k, bm in enumerate(matches):
        end = matches[k + 1].start() if k + 1 < len(matches) else len(body)
        frag = body[bm.end():end]
        frag = re.sub(r"<p>[^<]{0,120}</p>\s*$", "", frag)  # next headword paragraph, if any
        refs = list(dict.fromkeys(htmlmod.unescape(r) for r in REF.findall(frag)))
        entries.append({
            "label": bm.group(1).strip(),
            "part_of_speech": (bm.group(2) or "").strip().lower() or None,
            "strongs": bm.group(3) or None,
            "strongs_text": (" + ".join(dict.fromkeys(re.findall(r">([GH]\d+)<", bm.group(4) or ""))) or
                             re.sub(r"<[^>]+>", "", bm.group(4) or "").strip() or None),
            "transliteration": htmlmod.unescape(bm.group(5) or "").strip(),
            "text": html_to_text(frag),
            "references": refs,
        })
    return url, headword, entries


def extract() -> dict:
    files = sorted(p for p in VINES_DIR.glob("*.html") if not p.name.startswith("_"))
    if not files:
        raise SystemExit("No cached Vine's pages. Run: python -m ingest.vines_crawl")
    strongs = load_strongs_greek()
    if not strongs:
        raise SystemExit("Run the Strong's extractor first (Greek spellings come from it).")
    calc = Calculator(alphabet_rows_from_csv(ALPHABET_CSV))
    info = SOURCES["vines"]
    w = JsonlWriter("vines")
    pages_with_entries = 0
    parsed, xref_terms = [], {}
    for p in files:
        raw = p.read_text(encoding="utf-8")
        url, headword, entries = parse_page(raw)
        if not entries:
            # Cross-reference stubs: "* For ABOUND See ABUNDANCE" -> searching 'abound' finds the target entry
            targets = re.findall(r'\* For .{0,300}?See <a href="/vines/([^"]+)"', raw, re.S)
            if targets:
                for t in targets:
                    for term in headword_terms(headword):
                        xref_terms.setdefault(htmlmod.unescape(t), []).append(term)
            else:
                w.warn(p.name, "parse", "no sub-entries found (unusual layout)")
            continue
        parsed.append((url, headword, entries))
    for url, headword, entries in parsed:
        pages_with_entries += 1
        terms = headword_terms(headword)
        see_also = [t for t in xref_terms.get(headword, []) if t not in terms]
        terms = terms + see_also
        seen = set()
        for e in entries:
            label = e["label"] or "1"
            _id = f"vines:{slug(headword)}:{slug(label) or '1'}"
            n = 2
            while _id in seen or _id in w.ids:
                _id = f"vines:{slug(headword)}:{slug(label)}-{n}"
                n += 1
            seen.add(_id)
            st = strongs.get(e["strongs"]) if e["strongs"] else None
            doc = {
                "_id": _id,
                "record_type": "dictionary_entry",
                "language": "grc",
                "headword": headword,
                "entry_label": f"{label}, {e['part_of_speech'] or ''}, {e['strongs'] or e['strongs_text'] or 'no Strong’s'}".replace(", ,", ","),
                "part_of_speech": e["part_of_speech"],
                "strongs": e["strongs"],
                "transliteration": e["transliteration"],
                "transliteration_key": translit_key(e["transliteration"]),
                "english_terms": terms,
                "english_terms_norm": terms,
                "primary_terms": terms[:3],
                "english_terms_stem": sorted({english_stem(t) for t in terms if " " not in t}),
                "senses": [{"label": label, "definition": e["text"], "explanation": None,
                            "references": e["references"]}],
                "source": {"key": "vines", "name": info["name"], "url": url, "entry_label": label, "page": None},
            }
            if st:
                lemma = st["lemma"]
                c = calc.calculate(lemma, "grc")
                doc.update({
                    "lemma": lemma,
                    "lemma_letters": greek_letters(lemma),
                    "lemma_key": lemma_key(lemma, "grc"),
                    "characters": list(greek_letters(lemma)),
                    "lemma_provenance": {"from": "strongs_greek", "strongs": e["strongs"],
                                         "note": "Vine's gives transliteration only; Greek spelling from Strong's by number"},
                    "calc": {"system": c.system, "total": c.total, "complete": c.complete, "flags": c.flags},
                    "status": "verified",
                })
                if not translit_compatible(e["transliteration"], st["transliteration"]):
                    doc["status"] = "needs_review"
                    w.warn(_id, "join", f"transliteration {e['transliteration']!r} vs Strong's {st['transliteration']!r}")
            else:
                doc.update({"lemma": None, "lemma_letters": None, "lemma_key": None, "characters": [],
                            "calc": None, "status": "needs_review"})
                w.warn(_id, "join", f"no Strong's Greek match for {e['strongs'] or e['strongs_text']!r}")
            w.write("word_knowledge_base", doc)
    return w.close(source_version=f"studybible.info crawl; {len(files)} cached pages",
                   extra={"pages_with_entries": pages_with_entries})
