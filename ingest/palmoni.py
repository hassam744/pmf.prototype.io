"""Milo Mahan, Palmoni; or, The Numerals of Scripture (New York: Appleton, 1863) -> numerical_significance.

Only the chapters on the meaning of numbers are used:
  XII  The Dominical Number Eight examined and tested      (printed pp. 71-85)
  XIII The Numbers Seven, Nine, Thirteen                   (printed pp. 86-108)
  XIV  The Meanings of a few other Numerals               (printed pp. 109-119)
  Appendix C  The Number Six                              (printed pp. 176-)
The rest of the book is chronology and is not ingested.

Per number: Mahan's own statements of meaning ("The number three I have assumed as a symbol of ...")
and the paragraphs that discuss it, each with its printed page. OCR text of an 1863 scan: English is
readable, some letters are misread (kept as printed).
"""
from __future__ import annotations

import re

from config import SOURCES_DIR
from ingest.common import SOURCES, JsonlWriter, file_sha256
from ingest.numtext import WORD_VALUE, int_to_words, things_mentioned

PDF_NAME = "palmoni-mahan-1863.pdf"
PAGE_OFFSET = 6          # printed page = PDF page - 6 (checked on running headers pp. 16-176)
SECTIONS = [
    ("XII", "The Dominical Number Eight examined and tested", 77, 91, [8]),
    ("XIII", "The Numbers Seven, Nine, Thirteen, tried by the same Criterions", 92, 114, [7, 9, 13]),
    ("XIV", "The Meanings of a few other Numerals briefly indicated", 115, 125, None),
    ("Appendix C", "The Number Six", 182, 188, [6]),
]
NUMWORD = "|".join(sorted(WORD_VALUE, key=len, reverse=True))
STATEMENT = [
    re.compile(rf"\b(?:the\s+)?(?:number|numeral|figure)\s+({NUMWORD})\b[^.;:]{{0,30}}?\b(?:is|was|seems|appears|has|stands|represents|denotes|signifies|symbolizes)\b[^.;]{{5,260}}[.;]", re.I),
    re.compile(rf"\b({NUMWORD})\s+(?:is|was)\s+(?:the|a|an)\s+(?:number|symbol|sign|figure|numeral)\s+of\b[^.;]{{3,240}}[.;]", re.I),
]


def clean(text: str) -> str:
    t = re.sub(r"-\n(?=[a-z])", "", text)
    t = re.sub(r"(?<!\n)\n(?!\n)", " ", t)
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\n{2,}", "\n\n", t).strip()


def page_body(text: str) -> str:
    lines = [l for l in text.splitlines()]
    # drop the running header (page number + title) on the first non-empty line
    for i, l in enumerate(lines):
        if l.strip():
            if re.search(r"\d{1,3}\s*$|^\s*\d{1,3}\s|NUMERALS|NUMBER|APPENDIX|CHAPTER", l.strip().upper()) and len(l.strip()) < 80:
                lines = lines[i + 1:]
            break
    return clean("\n".join(lines))


def extract() -> dict:
    import pymupdf

    pdf = SOURCES_DIR / PDF_NAME
    if not pdf.exists():
        raise SystemExit(f"Put the Palmoni PDF at {pdf}")
    info = SOURCES["palmoni"]
    with pymupdf.open(pdf) as d:
        pages = [pg.get_text("text", sort=True) for pg in d]
    w = JsonlWriter("palmoni")
    per_number: dict[int, dict] = {}
    for label, title, first, last, numbers in SECTIONS:
        blocks = [{"pdf_page": p, "printed_page": p - PAGE_OFFSET, "text": page_body(pages[p - 1])}
                  for p in range(first, min(last, len(pages)) + 1)]
        # statements of meaning
        for b in blocks:
            for rx in STATEMENT:
                for m in rx.finditer(b["text"]):
                    n = WORD_VALUE.get(m.group(1).lower())
                    if not n or (numbers and n not in numbers and label != "XIV"):
                        continue
                    r = per_number.setdefault(n, {"statements": [], "passages": [], "sections": [], "blocks": []})
                    st = re.sub(r"\s+", " ", m.group(0)).strip()
                    if not any(st in x["text"] or x["text"] in st for x in r["statements"]):
                        r["statements"].append({"text": st, "printed_page": b["printed_page"], "pdf_page": b["pdf_page"],
                                                "section": f"{label}. {title}"})
        # numbers discussed in this section
        nums = numbers or sorted({WORD_VALUE[m.group(1).lower()] for b in blocks
                                  for m in re.finditer(rf"\bnumber\s+({NUMWORD})\b", b["text"], re.I)})
        for n in nums:
            word = int_to_words(n)
            r = per_number.setdefault(n, {"statements": [], "passages": [], "sections": [], "blocks": []})
            r["sections"].append({"label": label, "title": title, "printed_pages": [first - PAGE_OFFSET, last - PAGE_OFFSET],
                                  "pdf_pages": [first, last]})
            r["blocks"] += blocks
            for b in blocks:
                for para in b["text"].split("\n\n"):
                    if re.search(rf"\b{word}\b", para, re.I) and len(para) > 120 and len(r["passages"]) < 12:
                        r["passages"].append({"text": para.strip()[:1500], "printed_page": b["printed_page"],
                                              "pdf_page": b["pdf_page"], "section": f"{label}. {title}"})
    for n, r in sorted(per_number.items()):
        if not r["statements"] and not r["passages"]:
            continue
        doc = {
            "_id": f"palmoni:{n}",
            "number": n,
            "title": f"{int_to_words(n).title()} (Mahan, Palmoni)",
            "statements": r["statements"][:15],
            "passages": r["passages"],
            "sections": r["sections"],
            "things_mentioned": things_mentioned(n, r["blocks"]),
            "has_chapter": any(s["label"] in ("XII", "XIII", "Appendix C") for s in r["sections"]),
            "related": [], "mentions": [], "gematria_examples": [], "addenda": [],
            "source": {"key": "palmoni", "book": "Palmoni; or, The Numerals of Scripture", "author": "Milo Mahan",
                       "edition": "New York: D. Appleton, 1863", "name": info["name"], "url": info["url"],
                       "page_numbering": "printed page = PDF page − 6"},
            "ocr_note": "OCR of an 1863 scan: some letters are misread; quotations are kept as printed.",
            "status": "extracted",
        }
        w.write("numerical_significance", doc)
    return w.close(source_version=f"{PDF_NAME} sha256:{file_sha256(pdf)[:16]}")
