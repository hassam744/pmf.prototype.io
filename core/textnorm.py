"""Language detection and normalisation for search keys.

Search keys are deliberately lossy (no vowels/accents, final forms folded) so that
users can type with or without pointing. Calculation NEVER uses these keys: it works
from the stored original spelling (see core.calc).
"""
from __future__ import annotations

import re
import unicodedata

HEB_LETTERS = set(chr(c) for c in range(0x05D0, 0x05EB))
HEB_FINAL_TO_BASE = {"ך": "כ", "ם": "מ", "ן": "נ", "ף": "פ", "ץ": "צ"}
GRC_ARCHAIC = set("ϛϝϙϟϡ")


def is_hebrew_char(ch: str) -> bool:
    o = ord(ch)
    return 0x0590 <= o <= 0x05FF or 0xFB1D <= o <= 0xFB4F


def is_greek_char(ch: str) -> bool:
    o = ord(ch)
    return 0x0370 <= o <= 0x03FF or 0x1F00 <= o <= 0x1FFF


def detect_language(text: str) -> str:
    """Return 'hbo', 'grc', 'en', or 'unknown' based on script."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return "unknown"
    heb = sum(is_hebrew_char(c) for c in letters)
    grc = sum(is_greek_char(c) for c in letters)
    if heb and heb >= grc:
        return "hbo"
    if grc:
        return "grc"
    if all(c.isascii() or unicodedata.category(c).startswith("L") for c in letters):
        return "en"
    return "unknown"


def _decompose_hebrew(text: str) -> str:
    # Presentation forms (FB1D-FB4F) need compatibility decomposition; NFD handles the rest.
    out = []
    for ch in text:
        if 0xFB1D <= ord(ch) <= 0xFB4F:
            out.append(unicodedata.normalize("NFKD", ch))
        else:
            out.append(unicodedata.normalize("NFD", ch))
    return "".join(out)


def hebrew_letters(text: str) -> str:
    """Consonants only, in order, final forms preserved."""
    return "".join(c for c in _decompose_hebrew(text) if c in HEB_LETTERS)


def hebrew_key(text: str) -> str:
    return "".join(HEB_FINAL_TO_BASE.get(c, c) for c in hebrew_letters(text))


def greek_letters(text: str) -> str:
    """Base letters only, lowercased, accents/breathings/iota-subscript removed, ς preserved."""
    out = []
    for ch in unicodedata.normalize("NFD", text):
        if unicodedata.category(ch) == "Mn":
            continue
        if is_greek_char(ch) and ch.isalpha():
            out.append(ch.lower())
    return "".join(out)


def greek_key(text: str) -> str:
    return greek_letters(text).replace("ς", "σ")


def english_key(text: str) -> str:
    t = unicodedata.normalize("NFKC", text).lower().strip()
    t = re.sub(r"[^a-z' -]", "", t)
    return re.sub(r"\s+", " ", t).strip(" -'")


def translit_key(text: str) -> str:
    """ASCII-fold a transliteration: agapáō -> agapao, ʼâhab -> ahab."""
    t = unicodedata.normalize("NFD", text)
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = t.replace("ʼ", "").replace("ʻ", "").replace("'", "").lower()
    return re.sub(r"[^a-z]", "", t)


def english_stem(word: str) -> str:
    """Very light stemming used only as a secondary match."""
    w = english_key(word)
    for suf, rep in (("ies", "y"), ("ied", "y"), ("ing", ""), ("ed", ""), ("eth", ""), ("est", ""), ("es", ""), ("s", "")):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            return w[: -len(suf)] + rep
    return w


def lemma_key(text: str, language: str) -> str:
    if language == "hbo":
        return hebrew_key(text)
    if language == "grc":
        return greek_key(text)
    return english_key(text)


def english_variants(word: str) -> list[str]:
    """Plausible dictionary forms of an inflected English word (loved -> love, lov; mercies -> mercy)."""
    w = english_key(word)
    out = []
    rules = [("ies", "y"), ("ied", "y"), ("eth", ""), ("eth", "e"), ("est", ""), ("est", "e"), ("ing", ""),
             ("ing", "e"), ("ed", ""), ("ed", "e"), ("d", ""), ("es", ""), ("s", "")]
    for suf, rep in rules:
        if len(w) > len(suf) + 2 and w.endswith(suf):
            cand = w[: -len(suf)] + rep
            if cand not in out:
                out.append(cand)
    if len(w) > 4 and w[-1] == w[-2] and not w.endswith("ss"):
        out.append(w[:-1])
    return out
