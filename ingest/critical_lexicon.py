"""Bullinger, A Critical Lexicon and Concordance (1877) -> word_knowledge_base.

The English section (PDF pp. 22-923) lists, under each English headword, the Greek
words it translates, numbered, each with Bullinger's gloss/etymology, followed by
verse lists keyed to those numbers. This extractor reads the scan's OCR text layer
column by column and emits one record per (headword, Greek word), with page numbers.

Greek OCR is imperfect (accents, occasionally letters). Each Greek word is matched
to a Strong's Greek lemma by base letters; unmatched words are kept with
status 'needs_review' and are never used for calculation.
"""
from __future__ import annotations

import json
import re
import unicodedata

from config import PROCESSED_DIR, SOURCES_DIR
from core.calc import Calculator, alphabet_rows_from_csv
from core.textnorm import english_key, english_stem, greek_key, greek_letters, is_greek_char
from ingest.alphabets import CSV as ALPHABET_CSV
from ingest.common import SOURCES, JsonlWriter, file_sha256

PDF_NAME = "criticallexiconc00bull.pdf"
FIRST_PDF, LAST_PDF = 22, 923
PAGE_OFFSET = 2  # printed page = pdf page - 2 in the English section (header check on sample pages)

HEADWORD = re.compile(r"^[A-Z][A-Z' \-]{1,40}[.,]?(?:\s*\([^)]{1,40}\))?\s*[.,]?\s*(?:\[[^\]]{0,20}[\]|]?)?\s*[.,]?\s*\*?$")
ENTRY = re.compile(r"^(?:(\d{1,2}[a-z]?)[.,]\s*)?([^\s,;:()]{2,40})\s*,\s*(.*)$")
REF_LINE = re.compile(r"^(?:\d{1,2}[a-z]?[.,*]?\s*)?(?:—|-{2,}|[1-3]?\s?[A-Z][a-z]{1,8}\.?\s+[ivxlcIVXLC\d]+[.,])")


def greek_ratio(s: str) -> float:
    letters = [c for c in s if c.isalpha()]
    return sum(is_greek_char(c) for c in letters) / len(letters) if letters else 0.0


def column_lines(page) -> list[tuple[str, float]]:
    """Lines in reading order: left column then right column."""
    mid = page.rect.width / 2
    cols: dict[int, list] = {0: [], 1: []}
    for b in page.get_text("blocks"):
        x0, y0, x1, y1, text = b[:5]
        if not text.strip():
            continue
        col = 0 if (x0 + x1) / 2 < mid else 1
        cols[col].append((y0, x0, text))
    out = []
    for col in (0, 1):
        n = 0
        for y0, x0, text in sorted(cols[col]):
            for line in text.splitlines():
                line = line.strip()
                if not line:
                    continue
                n += 1
                # running header tokens at the top of each column ("AGE", "[ 38 ]", "AGR", OCR junk)
                if n <= 3 and y0 < 70 and (re.fullmatch(r"[A-Za-z]{1,4}|\[?\s*\d{1,3}\s*\]?", line)
                                           or len(line) <= 5):
                    continue
                out.append((line, x0))
    return out


def load_strongs_index() -> dict[str, list[dict]]:
    idx: dict[str, list[dict]] = {}
    path = PROCESSED_DIR / "strongs.jsonl"
    with open(path, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)["doc"]
            if d["language"] == "grc":
                idx.setdefault(d["lemma_key"], []).append(d)
    return idx


def clean_headword(s: str) -> str:
    s = re.sub(r"\[[^\]]*[\]|]?", "", s)
    s = re.sub(r"[.,*\s]+$", "", s.strip())
    return re.sub(r"\s+", " ", s)


def english_vocab() -> set[str]:
    vocab = set()
    with open(PROCESSED_DIR / "strongs.jsonl", encoding="utf-8") as f:
        for line in f:
            for t in json.loads(line)["doc"]["english_terms"]:
                vocab.update(t.split())
    return vocab


def parse(pages, vocab: set[str] | None = None) -> list[dict]:
    records = []
    headword = None
    current = None
    numbered_seen = False
    count_under_head = 0
    for pdf_page in range(FIRST_PDF, min(LAST_PDF, len(pages)) + 1):
        lines = column_lines(pages[pdf_page - 1])
        for k, (line, x0) in enumerate(lines):
            if HEADWORD.match(line) and greek_ratio(line.split("(")[0]) == 0 and len(line) > 1 and not line.startswith("See"):
                cand = clean_headword(line)
                first = re.split(r"[\s(]", cand.lower())[0]
                if vocab is not None and first not in vocab and len(first) < 5:
                    continue  # OCR noise / editors' sigla such as "G L T Tr"
                headword = cand
                current = None
                numbered_seen = False
                count_under_head = 0
                continue
            if line.startswith("See also") or line.startswith("See "):
                current = None
                continue
            m = ENTRY.match(line)
            # Once numbered entries started under a headword, an unnumbered "greek, text" line is a note.
            if m and headword and greek_ratio(m.group(2)) > 0.6 and (m.group(1) or not numbered_seen) \
                    and not (not m.group(1) and count_under_head > 0):
                numbered_seen = numbered_seen or bool(m.group(1))
                count_under_head += 1
                current = {"headword": headword, "number": m.group(1), "greek_ocr": m.group(2),
                           "gloss": m.group(3).strip(), "pdf_page": pdf_page,
                           "printed_page": pdf_page - PAGE_OFFSET}
                records.append(current)
                continue
            if current is not None:
                if REF_LINE.match(line) or HEADWORD.match(line):
                    current = None
                    continue
                if len(current["gloss"]) < 600:
                    current["gloss"] = (current["gloss"] + " " + line).strip()
    return records


def tidy_gloss(g: str) -> str:
    g = re.sub(r"-\s+(?=[a-z])", "", g)
    g = re.sub(r"\s+", " ", g)
    return g.strip()


def extract() -> dict:
    import pymupdf

    pdf = SOURCES_DIR / PDF_NAME
    if not pdf.exists():
        raise SystemExit(f"Put the Critical Lexicon PDF at {pdf}")
    strongs = load_strongs_index()
    calc = Calculator(alphabet_rows_from_csv(ALPHABET_CSV))
    info = SOURCES["critical_lexicon"]
    w = JsonlWriter("critical_lexicon")
    with pymupdf.open(pdf) as d:
        recs = parse(d, english_vocab())
    matched = 0
    counter: dict[str, int] = {}
    for r in recs:
        key = greek_key(r["greek_ocr"])
        cands = strongs.get(key, [])
        hw = r["headword"]
        terms = [t for t in [english_key(re.sub(r"\(.*?\)", "", hw))] if t]
        base = f"cl:{re.sub(r'[^a-z0-9]+', '-', hw.lower()).strip('-')}:{r['number'] or '0'}"
        counter[base] = counter.get(base, 0) + 1
        _id = base if counter[base] == 1 else f"{base}-{counter[base]}"
        doc = {
            "_id": _id,
            "record_type": "lexicon_concordance",
            "language": "grc",
            "headword": hw,
            "entry_label": f"{hw} {r['number'] or ''}".strip(),
            "english_terms": terms,
            "english_terms_norm": terms,
            "primary_terms": terms,
            "english_terms_stem": sorted({english_stem(t) for t in terms if " " not in t}),
            "greek_as_printed_ocr": r["greek_ocr"],
            "transliteration": None,
            "transliteration_key": None,
            "senses": [{"label": r["number"], "definition": tidy_gloss(r["gloss"]), "explanation": None,
                        "references": []}],
            "source": {"key": "critical_lexicon", "name": info["name"], "url": info["url"],
                       "page": r["printed_page"], "pdf_page": r["pdf_page"], "entry_label": r["number"]},
        }
        if len(cands) >= 1:
            nfc = unicodedata.normalize("NFC", r["greek_ocr"])
            exact = [x for x in cands if unicodedata.normalize("NFC", x["lemma"]) == nfc]
            st = exact[0] if exact else cands[0]
            matched += 1
            c = calc.calculate(st["lemma"], "grc")
            doc.update({
                "strongs": st["strongs"] if (exact or len(cands) == 1) else None,
                "strongs_candidates": [x["strongs"] for x in cands],
                "lemma": st["lemma"], "lemma_letters": greek_letters(st["lemma"]), "lemma_key": key,
                "transliteration": st["transliteration"],
                "characters": list(greek_letters(st["lemma"])),
                "lemma_provenance": {"from": "strongs_greek",
                                     "match": "exact_with_accents" if exact else "base_letters_only",
                                     "note": "OCR Greek matched to Strong's lemma. Base letters (which alone "
                                             "determine the numerical value) agree; accents "
                                             + ("agree too." if exact else "differ, so the Strong's link needs review.")},
                "calc": {"system": c.system, "total": c.total, "complete": c.complete, "flags": c.flags},
                "status": "verified" if exact else "needs_review",
            })
        else:
            doc.update({"strongs": None, "lemma": None, "lemma_letters": None, "lemma_key": key or None,
                        "characters": [], "calc": None, "status": "needs_review"})
            w.warn(_id, "match", f"OCR Greek {r['greek_ocr']!r} not found in Strong's")
        w.write("word_knowledge_base", doc)
    return w.close(source_version=f"{PDF_NAME} sha256:{file_sha256(pdf)[:16]}",
                   extra={"entries": len(recs), "strongs_matched": matched})
