"""E. W. Bullinger, Number in Scripture (1894) -> numerical_significance.

What is extracted (all verbatim OCR text with printed page numbers):
- Part II chapters, one per number heading (e.g. "SEVEN.", "ONE HUNDRED AND FIFTY AND THREE.")
- Running-header topics per page (e.g. "NINE: THE NUMBER OF JUDGMENT") as chapter themes
- Addenda entries (printed pp. 288-292)
- Relations between numbers, each with its evidence sentence and page:
    * opening statements of a chapter ("FOURTEEN, being a multiple of seven ...") -> status 'source_stated'
    * sections the book treats together (running header "EIGHT AND THIRTEEN") -> 'source_stated'
    * other arithmetic statements inside a chapter "(2 x 7)" etc. -> 'candidate' (needs review)
- Mentions "14 (2 X 7)" anywhere in the book -> mentions with formula and page
- Gematria statements ("888 is the number or gematria of the name 'Jesus'") -> gematria_examples

Known limitation: Hebrew and Greek in this scan's OCR text are garbled; every such
fragment is stored as-is with ocr_quality='latin_only_reliable'.
"""
from __future__ import annotations

import re
from pathlib import Path

import httpx

from config import SOURCES_DIR
from ingest.common import SOURCES, JsonlWriter, file_sha256
from ingest.numtext import things_mentioned

PDF_NAME = "numberinscriptur0000bull.pdf"
PAGE_OFFSET = 12          # printed page = pdf page - 12 (verified across 254 running headers)
PART2_FIRST_PDF = 61      # printed 49, "SPIRITUAL SIGNIFICANCE"
ADDENDA_FIRST_PDF = 300   # printed 288
INDEX_FIRST_PDF = 307     # printed 295

UNITS = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5, "SIX": 6, "SEVEN": 7, "EIGHT": 8, "NINE": 9,
         "TEN": 10, "ELEVEN": 11, "TWELVE": 12, "THIRTEEN": 13, "FOURTEEN": 14, "FIFTEEN": 15, "SIXTEEN": 16,
         "SEVENTEEN": 17, "EIGHTEEN": 18, "NINETEEN": 19}
TENS = {"TWENTY": 20, "THIRTY": 30, "FORTY": 40, "FIFTY": 50, "SIXTY": 60, "SEVENTY": 70, "EIGHTY": 80, "NINETY": 90}
NUMWORD = "|".join(list(UNITS) + list(TENS) + ["HUNDRED", "THOUSAND", "AND"])
HEADING = re.compile(rf"^((?:(?:{NUMWORD})[\s\-]*)+?)\s*[.,:]?\s*(?:[—–-]\s*-?)?\s*$")
X = r"\s*[xX×]\s*"
ARITH = re.compile(rf"(\d{{1,4}})\s*\(\s*(\d{{1,4}}(?:{X}\d{{1,4}}|\s*[+\-−]\s*\d{{1,4}})+)(?:\s*=\s*\d+)?\s*\)")
FORMULA_ONLY = re.compile(rf"\(\s*(\d{{1,4}}(?:{X}\d{{1,4}}|\s*[+\-−]\s*\d{{1,4}})+)(?:\s*=\s*(\d+))?\s*\)")
GEMATRIA = [
    re.compile(r"(\d{2,6})\s+is\s+the\s+(?:number\s+)?(?:or\s+)?(?:gematria|numerical\s+value|number)\s+of\s+(?:the\s+)?(?:name|word|words|phrase)?\s*[“\"'‘]+\s*([^”\"’]{1,60}?)\s*[”\"’]", re.I),
    re.compile(r"(?:gematria|numerical\s+value)\s+of\s+(?:the\s+)?(?:name|word|words)?\s*[“\"‘]?([^,;:”\"’]{2,50}?)[”\"’]?\s+is\s+(\d{2,6})", re.I),
]
RELWORDS = [
    ("multiple", re.compile(r"multiple\s+of\s+([a-z¢/]+)", re.I)),
    ("double", re.compile(r"double\s+(?:of\s+)?([a-z¢/]+)", re.I)),
    ("square", re.compile(r"square\s+of\s+([a-z¢/]+)", re.I)),
    ("cube", re.compile(r"cube\s+of\s+([a-z¢/]+)", re.I)),
    ("combination", re.compile(r"combination\s+of\s+([a-z¢/]+)", re.I)),
    ("product", re.compile(r"product\s+of\s+([a-z¢/]+)", re.I)),
    ("sum", re.compile(r"sum\s+of\s+([a-z¢/]+)", re.I)),
]


REVIEWS_CSV = Path(__file__).parent / "data" / "relation_reviews.csv"


def load_reviews() -> dict:
    """Reviewer decisions: number,related_number,relation,printed_page,decision(approved|rejected),reviewer,note."""
    import csv

    out = {}
    if REVIEWS_CSV.exists():
        with open(REVIEWS_CSV, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                dec = (row.get("decision") or "").strip().lower()
                if dec in ("approved", "rejected"):
                    key = (int(row["number"]), int(row["related_number"]), row["relation"].strip(),
                           int(row["printed_page"]) if row.get("printed_page") else None)
                    out[key] = {"decision": dec, "reviewer": row.get("reviewer"), "note": row.get("note")}
    return out


def words_to_int(s: str) -> int | None:
    toks = [t for t in re.split(r"[\s\-,]+", s.upper()) if t and t != "AND"]
    if not toks:
        return None
    total, cur = 0, 0
    for t in toks:
        if t in UNITS:
            cur += UNITS[t]
        elif t in TENS:
            cur += TENS[t]
        elif t == "HUNDRED":
            cur = max(cur, 1) * 100
        elif t == "THOUSAND":
            total += max(cur, 1) * 1000
            cur = 0
        else:
            return None
    return total + cur


def ocr_word_to_int(w: str) -> int | None:
    """Number word from OCR text, tolerating italic artefacts (¢wo -> two, /welve -> twelve)."""
    import difflib

    w = w.strip().upper().replace("¢", "T").replace("/", "T")
    if w.isdigit():
        return int(w)
    if w in UNITS or w in TENS:
        return words_to_int(w)
    cand = difflib.get_close_matches(w, list(UNITS) + list(TENS), n=1, cutoff=0.75)
    return words_to_int(cand[0]) if cand else None


def eval_formula(f: str) -> int | None:
    f = re.sub(X, "*", f).replace("−", "-")
    if not re.fullmatch(r"[\d\s*+\-]+", f):
        return None
    try:
        return int(eval(f, {"__builtins__": {}}))  # digits and + - * only (validated above)
    except Exception:
        return None


def formula_operands(f: str) -> list[int]:
    return [int(n) for n in re.findall(r"\d+", f)]


def load_pages(pdf: Path) -> list[str]:
    import pymupdf

    with pymupdf.open(pdf) as d:
        return [pg.get_text("text", sort=True) for pg in d]


def printed(pdf_page: int) -> int | None:
    return pdf_page - PAGE_OFFSET if pdf_page > PAGE_OFFSET else None


def split_header(text: str) -> tuple[str | None, list[str]]:
    """Return (running-header topic or None, body lines)."""
    lines = [l.rstrip() for l in text.splitlines()]
    nonempty = [i for i, l in enumerate(lines) if l.strip()]
    if not nonempty:
        return None, []
    first = lines[nonempty[0]].strip()
    is_header = bool(re.match(r"^\(?\s*\d{1,3}\s*\)?\.?\s", first) or re.search(r"\s\d{1,3}\s*\)?\.?$", first)
                     or "NUMBER" in first.upper() and "SCRIPTURE" in first.upper() or re.fullmatch(r"\(\s*\d+\s*\)", first))
    if is_header:
        topic = re.sub(r"^\(?\s*\d{1,3}\s*\)?\.?|\d{1,3}\s*\)?\.?$", "", first).strip()
        topic = re.sub(r"\s+", " ", topic).strip(" .,")
        if re.search(r"NUMBER\s*IN\s*:?\s*SCRIPTURE", topic.upper()) or not topic:
            topic = None
        return topic, lines[nonempty[0] + 1:]
    return None, lines[nonempty[0]:]


def clean_para_text(lines: list[str]) -> str:
    t = "\n".join(l.strip() for l in lines)
    t = re.sub(r"-\n(?=[a-z])", "", t)           # de-hyphenate
    t = re.sub(r"(?<!\n)\n(?!\n)", " ", t)        # join wrapped lines
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\n{2,}", "\n\n", t).strip()


def first_sentences(text: str, limit: int = 420) -> str:
    out = ""
    for sent in re.split(r"(?<=[.;])\s+(?=[A-Z“\"(])", text):
        if len(out) + len(sent) > limit and out:
            break
        out = (out + " " + sent).strip()
    return out[:limit + 200]


def find_headings(pages: list[str]) -> list[dict]:
    """Chapter headings in Part II and Addenda."""
    found = []
    for pdf_page in range(PART2_FIRST_PDF, INDEX_FIRST_PDF):
        topic, lines = split_header(pages[pdf_page - 1])
        for idx, raw in enumerate(lines):
            s = re.sub(r"\s+", " ", raw.strip())
            if not s or len(s) > 60 or s != s.upper():
                continue
            m = HEADING.match(s)
            if not m:
                continue
            n = words_to_int(m.group(1))
            if not n:
                continue
            # A heading is followed by prose (lower-case start or a capitalised sentence)
            nxt = next((l.strip() for l in lines[idx + 1: idx + 6] if l.strip()), "")
            if not nxt or (nxt.upper() == nxt and len(nxt) > 3):
                if not (nxt.upper().startswith("YEARS")):
                    continue
            found.append({"number": n, "heading": s.strip(" .,—-"), "pdf_page": pdf_page, "line": idx,
                          "zone": "addenda" if pdf_page >= ADDENDA_FIRST_PDF else "part2"})
    return found


def extract() -> dict:
    SOURCES_DIR.mkdir(parents=True, exist_ok=True)
    pdf = SOURCES_DIR / PDF_NAME
    info = SOURCES["bullinger_nis"]
    if not pdf.exists():
        r = httpx.get(info["download"], timeout=120, follow_redirects=True)
        r.raise_for_status()
        pdf.write_bytes(r.content)
    pages = load_pages(pdf)
    w = JsonlWriter("bullinger_nis")
    headers = {i + 1: split_header(t)[0] for i, t in enumerate(pages)}
    heads = find_headings(pages)

    # --- chapter segmentation ------------------------------------------------------------
    chapters: dict[int, dict] = {}
    addenda: dict[int, list] = {}
    for k, h in enumerate(heads):
        nxt = heads[k + 1] if k + 1 < len(heads) else None
        end_pdf = nxt["pdf_page"] if nxt else (INDEX_FIRST_PDF - 1)
        if h["zone"] == "part2" and nxt and nxt["zone"] == "addenda":
            end_pdf = ADDENDA_FIRST_PDF - 1
        blocks = []
        for pg in range(h["pdf_page"], end_pdf + 1):
            _, lines = split_header(pages[pg - 1])
            start = h["line"] + 1 if pg == h["pdf_page"] else 0
            stop = nxt["line"] if (nxt and pg == nxt["pdf_page"]) else len(lines)
            if nxt and pg > nxt["pdf_page"]:
                break
            if pg == h["pdf_page"] and nxt and nxt["pdf_page"] == pg:
                stop = nxt["line"]
            text = clean_para_text(lines[start:stop])
            if h["zone"] == "part2" and pg >= ADDENDA_FIRST_PDF:
                break
            if text:
                blocks.append({"pdf_page": pg, "printed_page": printed(pg), "text": text})
        if not blocks:
            continue
        rec = {"heading": h["heading"], "pdf_start": h["pdf_page"], "printed_start": printed(h["pdf_page"]),
               "pdf_end": blocks[-1]["pdf_page"], "printed_end": blocks[-1]["printed_page"], "blocks": blocks}
        if h["zone"] == "addenda":
            addenda.setdefault(h["number"], []).append(rec)
        elif h["number"] in chapters:   # e.g. TWO HUNDRED vs continued sections: keep first, append blocks
            chapters[h["number"]]["blocks"] += blocks
            chapters[h["number"]]["pdf_end"] = rec["pdf_end"]
            chapters[h["number"]]["printed_end"] = rec["printed_end"]
        else:
            chapters[h["number"]] = rec

    numbers: dict[int, dict] = {}

    def rec_for(n: int) -> dict:
        if n not in numbers:
            numbers[n] = {"number": n, "related": [], "mentions": [], "gematria_examples": [], "addenda": []}
        return numbers[n]

    # --- chapter records, themes, opening statements ------------------------------------------
    for n, ch in chapters.items():
        r = rec_for(n)
        themes = []
        for pg in range(ch["pdf_start"], ch["pdf_end"] + 1):
            t = headers.get(pg)
            if t and (re.search(r"NUM|SCRIP|SCRTP", t.upper()) or len(t) < 4
                      or sum(c.isalpha() for c in t) < 0.7 * len(t.replace(" ", ""))):
                t = None
            if t and t not in themes:
                themes.append(t)
        opening = first_sentences(ch["blocks"][0]["text"])
        if opening[:1].islower():  # heading is the sentence subject: "FOURTEEN, being a multiple of seven ..."
            opening = f"{ch['heading'].title()}, {opening}" if not opening.startswith("is ") else f"{ch['heading'].title()} {opening}"
        r.update({
            "title": ch["heading"].title(),
            "chapter_heading": ch["heading"],
            "significance_excerpt": opening,
            "themes": themes,
            "explanation_blocks": ch["blocks"],
            "page_range": {"printed": [ch["printed_start"], ch["printed_end"]], "pdf": [ch["pdf_start"], ch["pdf_end"]]},
            "has_chapter": True,
            # Bullinger's first test: groups of N things named in his chapter on N
            "things_mentioned": things_mentioned(n, ch["blocks"]),
        })
        # relations stated in the opening sentence(s)
        head_text = ch["heading"] + " " + opening
        for rel, rx in RELWORDS:
            for m in rx.finditer(opening[:400]):
                if re.match(r"\s+(?:of|numbers?)\b", opening[m.end():m.end() + 9]):
                    continue  # "a combination of two of the perfect numbers" is not a relation to 2
                other = ocr_word_to_int(m.group(1))
                if other and other != n:
                    r["related"].append({"number": other, "relation": rel, "formula": None,
                                         "evidence_quote": head_text[:300], "printed_page": ch["printed_start"],
                                         "pdf_page": ch["pdf_start"], "status": "source_stated",
                                         "basis": "opening statement of the chapter"})
        for m in FORMULA_ONLY.finditer(opening[:500]):
            val = eval_formula(m.group(1))
            if val == n:
                for other in sorted(set(formula_operands(m.group(1)))):
                    if other not in (n, 1):
                        r["related"].append({"number": other, "relation": "factor_or_term", "formula": m.group(1),
                                             "evidence_quote": head_text[:300], "printed_page": ch["printed_start"],
                                             "pdf_page": ch["pdf_start"], "status": "source_stated",
                                             "basis": "opening statement of the chapter"})

    # --- sections treated together (running header "EIGHT AND THIRTEEN", "SIX AND SEVEN") ------
    for pg, topic in headers.items():
        if not topic or pg < PART2_FIRST_PDF or pg >= ADDENDA_FIRST_PDF:
            continue
        head = topic.split(":")[0]
        parts = re.split(r"\s+AND\s+", re.sub(r"\s+TOGETHER.*$", "", head.upper()))
        single = all(p.strip() in UNITS or p.strip() in TENS for p in parts)
        if len(parts) == 2 and single:
            a, b = words_to_int(parts[0]), words_to_int(parts[1])
            if a and b and a != b and a < 1000 and b < 1000:
                for x, y in ((a, b), (b, a)):
                    rel = rec_for(x)["related"]
                    if not any(e["number"] == y and e["relation"] == "treated_together" for e in rel):
                        rel.append({"number": y, "relation": "treated_together", "formula": None,
                                    "evidence_quote": f"Running header: {topic}", "printed_page": printed(pg),
                                    "pdf_page": pg, "status": "source_stated",
                                    "basis": "the book discusses these numbers in a joint section"})

    # --- candidate relations inside chapters, mentions and gematria across the book -----------
    for pg in range(13, INDEX_FIRST_PDF):
        _, lines = split_header(pages[pg - 1])
        text = clean_para_text(lines)
        for m in ARITH.finditer(text):
            n = int(m.group(1))
            val = eval_formula(m.group(2))
            if val != n or n < 2:
                continue
            ctx = text[max(0, m.start() - 160): m.end() + 80].replace("\n", " ")
            rec_for(n)["mentions"].append({"formula": m.group(2).replace("X", "x"), "context": ctx,
                                           "printed_page": printed(pg), "pdf_page": pg,
                                           "match_type": "arithmetic_mention"})
            if n in chapters and chapters[n]["pdf_start"] <= pg <= chapters[n]["pdf_end"]:
                for other in sorted(set(formula_operands(m.group(2)))):
                    if other not in (n, 1) and not any(e["number"] == other for e in rec_for(n)["related"]):
                        rec_for(n)["related"].append({"number": other, "relation": "factor_or_term",
                                                      "formula": m.group(2).replace("X", "x"), "evidence_quote": ctx,
                                                      "printed_page": printed(pg), "pdf_page": pg,
                                                      "status": "candidate",
                                                      "basis": "arithmetic statement inside the number's chapter"})
        for rx in GEMATRIA:
            for m in rx.finditer(text):
                a, b = m.group(1), m.group(2)
                num, word = (int(a), b) if a.isdigit() else (int(b), a)
                ctx = text[max(0, m.start() - 120): m.end() + 120].replace("\n", " ")
                rec_for(num)["gematria_examples"].append({
                    "word_as_printed": word.strip().strip(".,;: "), "value": num, "context": ctx,
                    "printed_page": printed(pg), "pdf_page": pg, "ocr_quality": "latin_only_reliable",
                    "status": "candidate"})

    for n, recs in addenda.items():
        for a in recs:
            rec_for(n)["addenda"].append({"text": " ".join(b["text"] for b in a["blocks"])[:3000],
                                          "printed_page": a["printed_start"], "pdf_page": a["pdf_start"]})

    # --- Bullinger's own summary of the four "perfect" numbers (printed p. 107 / p. 23) -------
    summary_pages = [pg for pg in range(13, INDEX_FIRST_PDF) if re.search(r"denotes\s+spiritual\s+perfection", pages[pg - 1])]
    for pg in summary_pages[:1]:
        text = clean_para_text(split_header(pages[pg - 1])[1])
        for word, n in (("Three", 3), ("Seven", 7), ("Ten", 10), ("Twelve", 12)):
            m = re.search(rf"{word}\s+denotes\s+([a-z]+\s+perfection)", text)
            if m:
                r = rec_for(n)
                phrase = m.group(1)
                fixed = phrase.replace("dvine", "divine")
                r["significance_summary"] = {"text": f"{word} denotes {fixed}", "printed_page": printed(pg),
                                             "pdf_page": pg, "ocr_text": f"{word} denotes {phrase}",
                                             "ocr_corrected": fixed != phrase}

    # --- human review decisions (ingest/data/relation_reviews.csv) ---------------------------------
    reviews = load_reviews()
    for n, r in numbers.items():
        for e in r["related"]:
            dec = reviews.get((n, e["number"], e["relation"], e["printed_page"]))
            if dec:
                e["status"] = dec["decision"]
                e["reviewed_by"] = dec.get("reviewer") or None
                e["review_note"] = dec.get("note") or None

    # --- write ----------------------------------------------------------------------------------
    for n, r in sorted(numbers.items()):
        # de-duplicate
        seen = set()
        r["related"] = [e for e in r["related"]
                        if (k := (e["number"], e["relation"], e["printed_page"])) not in seen and not seen.add(k)]
        seen = set()
        r["mentions"] = [e for e in r["mentions"] if (k := (e["printed_page"], e["formula"])) not in seen and not seen.add(k)]
        seen = set()
        r["gematria_examples"] = [e for e in r["gematria_examples"]
                                  if (k := (e["printed_page"], e["word_as_printed"])) not in seen and not seen.add(k)]
        r.setdefault("has_chapter", False)
        r.setdefault("title", None)
        doc = {
            "_id": f"nis:{n}",
            **r,
            "match_type": "exact_chapter" if r["has_chapter"] else "no_chapter",
            "section": "Part II – Spiritual Significance" if r["has_chapter"] else None,
            "source": {"key": "bullinger_nis", "book": "Number in Scripture", "edition": "1894, Eyre & Spottiswoode",
                       "name": info["name"], "url": info["url"], "page_numbering": "printed page = PDF page − 12"},
            "ocr_note": "Text is the scan's OCR. English is reliable; Hebrew/Greek fragments and some digits may be garbled.",
            "status": "extracted",
        }
        if not r["has_chapter"] and not (r["gematria_examples"] or r["mentions"] or r["addenda"] or r["related"]):
            continue
        w.write("numerical_significance", doc)
    return w.close(source_version=f"{PDF_NAME} sha256:{file_sha256(pdf)[:16]} ({len(pages)} pages)",
                   extra={"chapters": sorted(chapters), "addenda_numbers": sorted(addenda)})
