"""Helpers shared by the number-significance extractors (Bullinger, Mahan)."""
from __future__ import annotations

import re
from collections import Counter

UNITS = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
         "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
WORD_VALUE = {w: i for i, w in enumerate(UNITS) if w} | {w: i * 10 for i, w in enumerate(TENS) if w}

# Words after a number that are not "things" (grammar words, other numbers, units of counting)
NOT_THINGS = {"and", "or", "of", "the", "to", "is", "are", "was", "were", "be", "in", "which", "that", "times",
              "hundred", "thousand", "fold", "a", "an", "as", "by", "for", "from", "with", "at", "on", "it", "its",
              "times", "more", "other", "others", "such", "these", "those", "great", "first", "last", "out",
              "multiplied", "together", "added", "were", "being", "is", "but", "not", "only", "then", "also"}


IRREGULAR_PLURALS = {"men", "women", "children", "people", "feet", "teeth", "oxen", "sheep", "cattle", "brethren",
                     "kine", "geese", "mice", "elders", "seraphim", "cherubim"}
VERBS = {"is", "was", "has", "does", "goes", "enters", "seems", "appears", "stands", "makes", "takes", "gives", "comes",
         "means", "remains", "becomes", "occurs", "follows", "contains", "forms", "marks", "represents", "denotes",
         "signifies", "points", "refers", "brings", "leads", "agrees", "corresponds", "answers", "begins", "ends",
         "consists", "belongs", "this", "thus", "also", "always", "again", "there", "here", "times"}


COUNTING_WORDS = {"ones", "twos", "threes", "fours", "fives", "sixes", "sevens", "eights", "nines", "tens", "twelves",
                  "hundreds", "thousands", "units", "numbers", "figures", "factors", "multiples", "parts", "places"}


def is_plural_noun(w: str) -> bool:
    if w in COUNTING_WORDS:
        return False
    if w in IRREGULAR_PLURALS:
        return True
    return (len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is", "ous")) and w not in VERBS)


def int_to_words(n: int) -> str | None:
    if n <= 0 or n >= 1000:
        return None
    parts = []
    h, rest = divmod(n, 100)
    if h:
        parts.append(f"{UNITS[h]} hundred")
    if rest:
        if parts:
            parts.append("and")
        if rest < 20:
            parts.append(UNITS[rest])
        else:
            t, u = divmod(rest, 10)
            parts.append(TENS[t] + (f"-{UNITS[u]}" if u else ""))
    return " ".join(parts)


def things_mentioned(n: int, blocks: list[dict], limit: int = 30) -> list[dict]:
    """Groups of N things named in the text, e.g. 'seven churches', 'twelve tribes' (Bullinger's first test).

    blocks: [{"text": ..., "printed_page": ..., "pdf_page": ...}]. Returns phrases with the pages they occur on.
    """
    word = int_to_words(n)
    if not word:
        return []
    word_rx = re.escape(word).replace(r"\-", r"[\-\s]?").replace(r"\ ", r"\s+")
    rx = re.compile(rf"\b{word_rx}\s+([a-z][a-z'\-]+(?:\s+(?:of\s+)?[a-z][a-z'\-]+)?)", re.I)
    found: dict[str, dict] = {}
    counts: Counter = Counter()
    if n < 2:
        return []   # a "group" needs at least two things
    for b in blocks:
        for m in rx.finditer(b["text"]):
            words = [x.strip("'-") for x in m.group(1).lower().split()]
            phrase = None
            # "seven churches" | "four living creatures" | "twelve tribes of Israel" -> stop at the first plural noun
            for k, wd in enumerate(words[:2]):
                if wd in NOT_THINGS or wd in VERBS or len(wd) < 3 or wd in WORD_VALUE:
                    break
                if is_plural_noun(wd):
                    phrase = " ".join(words[: k + 1])
                    break
            if not phrase:
                continue
            key = f"{word} {phrase}"
            counts[key] += 1
            f = found.setdefault(key, {"phrase": key, "pages": [], "pdf_pages": [],
                                       "example": b["text"][max(0, m.start() - 90): m.end() + 90].replace("\n", " ")})
            if b.get("printed_page") not in f["pages"]:
                f["pages"].append(b.get("printed_page"))
                f["pdf_pages"].append(b.get("pdf_page"))
    out = []
    for key, c in counts.most_common(limit):
        f = found[key]
        f["count"] = c
        out.append(f)
    return out
