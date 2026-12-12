"""Golden tests for the numerical calculation engine (letter by letter)."""
from pathlib import Path

import pytest

from core.calc import Calculator, alphabet_rows_from_csv
from core.textnorm import detect_language, greek_key, hebrew_key

CSV = Path(__file__).resolve().parents[1] / "ingest" / "data" / "alphabets.csv"


@pytest.fixture(scope="module")
def calc():
    return Calculator(alphabet_rows_from_csv(CSV))


@pytest.mark.parametrize("word,lang,total", [
    ("אָהַב", "hbo", 8),          # 'ahab H157: 1+5+2
    ("שָׁלוֹם", "hbo", 376),       # 300+30+6+40 (final mem = 40, standard)
    ("μένω", "grc", 895),          # 40+5+50+800
    ("ἀγαπάω", "grc", 886),        # 1+3+1+80+1+800
    ("Ἰησοῦς", "grc", 888),        # 10+8+200+70+400+200 (final sigma = 200)
    ("ἀγάπη", "grc", 93),          # 1+3+1+80+8
    ("יהוה", "hbo", 26),           # 10+5+6+5
])
def test_standard_totals(calc, word, lang, total):
    r = calc.calculate(word, lang)
    assert r.total == total and r.complete


def test_bullinger_finals(calc):
    assert calc.calculate("שָׁלוֹם", "hbo", "bullinger_1894_finals").total == 936  # final mem 600


def test_hebrew_alphabet_sums_to_1495(calc):
    # Menorah page: the 22 letters sum to 1495
    assert calc.calculate("אבגדהוזחטיכלמנסעפצקרשת", "hbo").total == 1495


def test_final_sigma_is_not_stigma(calc):
    assert calc.calculate("ς", "grc").total == 200
    assert calc.calculate("ϛ", "grc").total == 6


def test_marks_have_no_value_and_order_preserved(calc):
    r = calc.calculate("אָהַב", "hbo")
    assert [l.char for l in r.letters] == ["א", "ה", "ב"]
    assert all(o.kind == "mark" for o in r.other_characters)


def test_iota_subscript_flagged(calc):
    r = calc.calculate("ᾠδή", "grc")       # omega with iota subscript
    assert "iota_subscript_not_counted" in r.flags
    assert r.total == 800 + 4 + 8


def test_unsupported_characters_make_result_incomplete(calc):
    r = calc.calculate("אב1", "hbo")
    assert not r.complete and "unsupported_characters" in r.flags and r.total == 3


def test_presentation_form_decomposes(calc):
    assert calc.calculate("שׁ", "hbo").total == 300   # shin with shin dot (presentation form)


def test_ordinal(calc):
    assert calc.calculate("ת", "hbo", "hebrew_ordinal").total == 22
    assert calc.calculate("ω", "grc", "greek_ordinal").total == 24


def test_language_detection_and_keys():
    assert detect_language("love") == "en"
    assert detect_language("שָׁלוֹם") == "hbo"
    assert detect_language("ἀγάπη") == "grc"
    assert hebrew_key("שָׁלוֹם") == "שלומ"
    assert greek_key("Ἰησοῦς") == "ιησουσ"
