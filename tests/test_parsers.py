"""Parser unit tests (no network, no database)."""
from ingest.bullinger_nis import eval_formula, ocr_word_to_int, words_to_int
from ingest.strongs import kjv_terms
from ingest.vines import headword_terms, parse_page, translit_compatible

VINES_HTML = """<!-- source-url: https://studybible.info/vines/Abide,%20Abode -->
<div class="maintext"><h1>Abide, Abode - Vine's Expository Dictionary of New Testament Words</h1>
<div style="clear:both;"><p>Abide, Abode</p> [ A-1,Verb,<a class="strongs" href="/strongs/G3306" title="G3306">G3306</a>, <i>meno</i> ]
<br />  used (a) of place, e.g., <a class="reference" href="/x/Matthew%2010:11" title="Matthew 10:11 TR-KJV_Strongs-ERV">Matthew 10:11</a>
[ B-1,Noun,<a class="strongs" href="/strongs/G3438" title="G3438">G3438</a>, <i>mone</i> ]
<br />  an abode, <a class="reference" href="/x/John%2014:2" title="John 14:2 TR-KJV_Strongs-ERV">John 14:2</a>
<div style="margin-top:2em;"></div>"""


def test_vines_parse():
    url, hw, entries = parse_page(VINES_HTML)
    assert hw == "Abide, Abode" and url.endswith("Abode")
    assert [(e["label"], e["strongs"], e["transliteration"]) for e in entries] == [("A-1", "G3306", "meno"), ("B-1", "G3438", "mone")]
    assert entries[0]["references"] == ["Matthew 10:11"]
    assert headword_terms("Anger, Angry (to be)") == ["anger", "angry"]
    assert translit_compatible("hupomeno", "hypoménō")


def test_kjv_terms():
    assert kjv_terms("(be-) love(-d, -ly, -r), like, friend.") == ["love", "like", "friend"]
    assert "patrimony" in kjv_terms("chief, (fore-) father(-less), [idiom] patrimony, principal. Compare names in 'Abi-'.")


def test_number_words():
    assert words_to_int("ONE HUNDRED AND FIFTY AND THREE") == 153
    assert words_to_int("SIX HUNDRED AND SIXTY SIX") == 666
    assert words_to_int("TWENTY-FOUR") == 24
    assert ocr_word_to_int("¢wo") == 2 and ocr_word_to_int("/welve") == 12
    assert eval_formula("2 X 7") == 14 and eval_formula("12 - 1") == 11
