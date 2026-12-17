"""Hebrew / Greek numerical calculation engine.

Rules (documented in the design doc, "Numerical calculation methodology"):
- Only letters in the alphabet table have values; the total is a plain sum.
- Hebrew points/cantillation and Greek accents/breathings carry no value and are
  listed in the breakdown as 'mark'.
- Greek iota subscript is not counted and is flagged.
- Final forms are looked up as themselves; the selected system decides their value.
- Anything not recognised is 'unsupported' and makes the result incomplete.
"""
from __future__ import annotations

import unicodedata
from dataclasses import asdict, dataclass, field

from core.textnorm import _decompose_hebrew

SYSTEMS = {
    "hbo": ["mispar_hechrechi_standard", "bullinger_1894_finals", "hebrew_ordinal", "mispar_katan"],
    "grc": ["greek_isopsephy_standard", "greek_ordinal"],
}
DEFAULT_SYSTEM = {"hbo": "mispar_hechrechi_standard", "grc": "greek_isopsephy_standard"}
SYSTEM_LABELS = {
    "mispar_hechrechi_standard": "Standard Hebrew gematria (final letters = base value)",
    "bullinger_1894_finals": "Mispar Gadol – final letters 500–900 (Bullinger 1894 table, p. 48)",
    "mispar_katan": "Mispar Katan – reduced value (zeros dropped: י=1, ק=1, ת=4)",
    "hebrew_ordinal": "Hebrew ordinal (alphabet position)",
    "greek_isopsephy_standard": "Standard Greek isopsephy",
    "greek_ordinal": "Greek ordinal (position in the 24-letter alphabet)",
}
SKIP_CHARS = {" ", "\u05be", "\u05c0", "\u05c3", "\u05f3", "\u05f4", "-", "\u2019", "'", ".", ",", "\u00b7", ";",
              "\u1fbd", "\u02bc", "\u1fbf", "\u00b6", "\u00ac", "/"}  # incl. Greek koronis / elision mark (\u03ba\u03b1\u03c4\u1fbd)
IOTA_SUBSCRIPT = "ͅ"


@dataclass
class CharResult:
    char: str
    kind: str  # letter | mark | skipped | unsupported
    name: str | None = None
    value: int | None = None
    alphabet_id: str | None = None
    note: str | None = None


@dataclass
class CalcResult:
    word: str
    language: str
    system: str
    system_label: str
    total: int
    complete: bool
    letters: list[CharResult] = field(default_factory=list)
    other_characters: list[CharResult] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["letter_count"] = len(self.letters)
        return d


class Calculator:
    """Built from alphabet_numerical_values documents (DB or CSV-derived)."""

    def __init__(self, alphabet_rows: list[dict]):
        self.table: dict[tuple[str, str, str], dict] = {}
        for r in alphabet_rows:
            self.table[(r["language"], r["system"], r["character"])] = r

    def calculate(self, word: str, language: str, system: str | None = None) -> CalcResult:
        if language not in SYSTEMS:
            raise ValueError(f"Numerical calculation is only defined for Hebrew and Greek, not {language!r}")
        system = system or DEFAULT_SYSTEM[language]
        if system not in SYSTEMS[language]:
            raise ValueError(f"Unknown system {system!r} for {language}")
        text = _decompose_hebrew(word) if language == "hbo" else unicodedata.normalize("NFD", word)
        res = CalcResult(word=word, language=language, system=system,
                         system_label=SYSTEM_LABELS[system], total=0, complete=True)
        for ch in text:
            key = ch.lower() if language == "grc" else ch
            row = self.table.get((language, system, key))
            if row is not None:
                res.letters.append(CharResult(char=ch, kind="letter", name=row["name"], value=row["value"],
                                              alphabet_id=row["_id"]))
                res.total += row["value"]
                continue
            cat = unicodedata.category(ch)
            if ch == IOTA_SUBSCRIPT:
                res.other_characters.append(CharResult(char=ch, kind="mark", name="iota subscript",
                                                       note="not counted (convention)"))
                if "iota_subscript_not_counted" not in res.flags:
                    res.flags.append("iota_subscript_not_counted")
            elif cat == "Mn":
                res.other_characters.append(CharResult(char=ch, kind="mark", name=unicodedata.name(ch, "mark").lower(),
                                                       note="vowel point / accent: no value"))
            elif ch in SKIP_CHARS or cat.startswith("Z") or cat.startswith("P"):
                res.other_characters.append(CharResult(char=ch, kind="skipped", note="space or punctuation"))
            else:
                res.other_characters.append(CharResult(char=ch, kind="unsupported",
                                                       name=unicodedata.name(ch, "unknown"),
                                                       note="no value in the alphabet table"))
                res.complete = False
                if "unsupported_characters" not in res.flags:
                    res.flags.append("unsupported_characters")
        if language == "hbo" and any(c.char in "ךםןףץ" for c in res.letters):
            res.flags.append("contains_final_forms")
        if not res.letters:
            res.complete = False
            res.flags.append("no_letters")
        return res

    def all_systems(self, word: str, language: str) -> list[dict]:
        return [self.calculate(word, language, s).to_dict() for s in SYSTEMS[language]]


def alphabet_rows_from_csv(path) -> list[dict]:
    """Expand the hand-keyed CSV into one row per (character, system)."""
    import csv

    rows = []
    sys_cols = {
        "hbo": [("mispar_hechrechi_standard", "standard_value"), ("bullinger_1894_finals", "bullinger_value"),
                ("hebrew_ordinal", "ordinal_value"), ("mispar_katan", "katan_value")],
        "grc": [("greek_isopsephy_standard", "standard_value"), ("greek_ordinal", "ordinal_value")],
    }
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            # Mispar Katan: the standard value with its zeros dropped (finals as their base letter)
            r["katan_value"] = str(r["standard_value"]).rstrip("0") if r["language"] == "hbo" else ""
            for system, col in sys_cols[r["language"]]:
                if not r[col]:
                    continue
                rows.append({
                    "_id": f"{r['language']}:{r['character']}:{system}",
                    "language": r["language"],
                    "character": r["character"],
                    "codepoint": f"U+{ord(r['character']):04X}",
                    "unicode_name": unicodedata.name(r["character"]),
                    "name": r["name"],
                    "transliteration": r["transliteration"],
                    "position": int(r["position"]) if r["position"] else None,
                    "base_letter": r["base_letter"] or None,
                    "is_final_form": r["is_final_form"] == "true",
                    "archaic": r["archaic"] == "true",
                    "value": int(r[col]),
                    "system": system,
                    "system_label": SYSTEM_LABELS[system],
                    "notes": r["notes"] or None,
                })
    return rows
