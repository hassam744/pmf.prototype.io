"""Per-lexeme occurrence lists for dispensational counting (collection `lexeme_occurrences`).

One small document per Strong's number:
    o  – verse order of every occurrence, in Bible order (book*1e6 + chapter*1e3 + verse; a verse
         appears once per occurrence, so len(o) is the word count)
    e  – Greek only, parallel to o: edition bit mask, 1 = Nestle-Aland 28 (critical text),
         2 = Textus Receptus (Scrivener 1894, the Greek behind the KJV)
    g  – the English glosses used for the word in each dispensation (top 30 with counts; the rest summed as "…other")

Counting rules (textual evidence, STEPBible TAHOT/TAGNT):
  * Hebrew: rows of the Leningrad text (type L…) and Qere readings (type Q…); Ketiv-only (K),
    restored (R), and other-source (X, V) rows are not counted.  Only the main lexeme of a word is
    counted; prefixed prepositions and articles (H9xxx) are not.
  * Greek: for every word slot, the main reading and each listed variant reading are attributed to
    the editions that the source lists for them.  A lexeme counts in NA28 if any reading of the slot
    with that lexeme is listed for NA28, and likewise for TR.  Slots in neither edition are skipped.
Storage is about 6 MB (ints only).
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

from core.dispensations import BOOK_INDEX, dispensation_of, order_of
from ingest.common import JsonlWriter
from ingest.stepbible import REF, _bible_files, norm_strong, repo_dir, repo_version

COLLECTION = "lexeme_occurrences"
NA, TR = 1, 2
ALT = re.compile(r"\(\w=[^)]*\)\s*(.*?)\s+-\s+([GH]\d+[A-Za-z]?)=\S*\s+in:\s*([^;]+)")
GLOSS_DROP = re.compile(r"\[[^\]]*\]|<[^>]*>|[.,;:!?\"'“”‘’()]")


def edition_bits(eds: str) -> int:
    toks = set(re.findall(r"[A-Za-z]+\d*", eds or ""))
    return (NA if "NA28" in toks else 0) | (TR if "TR" in toks else 0)


def clean_gloss(s: str) -> str:
    s = GLOSS_DROP.sub(" ", (s or "").replace("/", " ")).lower()
    return " ".join(s.split())


def extract() -> dict:
    d = repo_dir()
    w = JsonlWriter("stepbible_occurrences")
    occ: dict[str, list] = defaultdict(list)          # strongs -> [(order, bits)]
    glosses: dict[str, dict] = defaultdict(lambda: defaultdict(Counter))
    lang_of: dict[str, str] = {}
    rows = skipped = 0
    for lang, path in _bible_files(d):
        with open(path, encoding="utf-8") as f:
            for line in f:
                if not re.match(r"^[1-3]?[A-Za-z]{2,3}\.\d+\.\d+", line):
                    continue
                cols = line.rstrip("\n").split("\t")
                m = REF.match(cols[0].strip())
                if not m:
                    continue
                book, ch, vs, _ach, _avs, _wn, ttype = m.groups()
                if book not in BOOK_INDEX:
                    w.warn(cols[0][:40], "parse", f"unknown book {book}")
                    continue
                order = order_of(book, int(ch), int(vs))
                disp = dispensation_of(order) or "?"
                rows += 1
                readings: dict[str, list] = {}            # strongs -> [bits, gloss]
                if lang == "hbo":
                    if ttype and not ttype[0] in "LQ":
                        skipped += 1
                        continue
                    mm = re.search(r"\{([HG]\d{4}[A-Za-z]?)\}", cols[4])
                    s, _ = norm_strong(mm.group(1) if mm else "")
                    if s:
                        readings[s] = [0, cols[3]]
                else:
                    s, _ = norm_strong(cols[3].split("=")[0])
                    if s:
                        readings[s] = [edition_bits(cols[5] if len(cols) > 5 else ""), cols[2]]
                    for gloss, alt_s, eds in ALT.findall(cols[6] if len(cols) > 6 else ""):
                        s2, _ = norm_strong(alt_s)
                        if not s2:
                            continue
                        r = readings.setdefault(s2, [0, gloss])
                        r[0] |= edition_bits(eds)
                    readings = {k: v for k, v in readings.items() if v[0]}
                    if not readings:
                        skipped += 1
                        continue
                for s, (bits, gloss) in readings.items():
                    occ[s].append((order, bits))
                    lang_of[s] = lang
                    g = clean_gloss(gloss)
                    if g:
                        glosses[s][disp][g] += 1
    for s, items in occ.items():
        items.sort()
        doc = {"_id": s, "strongs": s, "language": lang_of[s], "o": [o for o, _ in items], "n": len(items),
               "g": {k: [[t, c] for t, c in v.most_common(30)] + ([["…other", sum(v.values()) - sum(c for _, c in v.most_common(30))]] if len(v) > 30 else []) for k, v in glosses[s].items()}}
        if lang_of[s] == "grc":
            doc["e"] = [b for _, b in items]
            doc["n_na"] = sum(1 for _, b in items if b & NA)
            doc["n_tr"] = sum(1 for _, b in items if b & TR)
        w.write(COLLECTION, doc)
    return w.close(source_version=f"STEPBible-Data git {repo_version(d)}",
                   extra={"rows": rows, "skipped_rows": skipped, "lexemes": len(occ)})
