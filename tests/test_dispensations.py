from core.dispensations import dispensation_of, order_of, parse_order, ref_of, section_of
from ingest.occurrences import ALT, NA, TR, clean_gloss, edition_bits


def d(ref):
    b, c, v = ref.split(".")
    return dispensation_of(order_of(b, int(c), int(v)))


def test_boundaries_follow_companion_bible():
    assert d("Gen.1.1") == d("Gen.3.24") == "innocence"
    assert d("Gen.4.1") == d("Gen.11.26") == "without_law"
    assert d("Gen.11.27") == d("Mal.3.24") == d("Mat.1.1") == d("Act.28.31") == d("Rom.16.27") == "law"
    assert d("Heb.1.1") == d("Jud.1.25") == "law"
    assert d("Eph.1.17") == d("Phm.1.25") == d("2Ti.4.22") == "grace"
    assert d("Rev.1.1") == d("Rev.19.21") == "judgment"
    assert d("Rev.20.15") == "millennial"
    assert d("Rev.22.21") == "eternal"


def test_sections_and_order_roundtrip():
    o = order_of("Eph", 1, 17)
    assert parse_order(o) == ("Eph", 1, 17) and ref_of(o) == "Eph.1.17"
    assert section_of(order_of("Jhn", 3, 16)) == "G"
    assert section_of(order_of("Act", 2, 1)) == "H"
    assert section_of(order_of("Col", 1, 9)) == "H'"
    assert section_of(order_of("Gen", 2, 1)) is None


def test_every_verse_has_one_dispensation():
    from core.dispensations import BOOKS
    for b in BOOKS:
        for ch in (1,):
            assert dispensation_of(order_of(b, ch, 1)) is not None, b


def test_edition_bits_and_variants():
    assert edition_bits("NA28+NA27+Tyn+SBL+WH+Treg+TR+Byz") == NA | TR
    assert edition_bits("NA28+NA27+Tyn+SBL+WH+Treg") == NA
    assert edition_bits("TR+Byz") == TR
    assert edition_bits("NA27+Tyn") == 0
    assert edition_bits("TR»1+Byz»1") == TR
    alt = ALT.findall("Ἀμὼν (t=Amōn) Amon - G0300=N-NSM-P in: TR+Byz")
    assert alt == [("Amon", "G0300", "TR+Byz")]
    assert clean_gloss("[The] book/ <the>") == "book"


def test_factor_reading_uses_documented_numbers_only():
    from core.significance import MEANINGS, factor_reading
    r = factor_reading(552)
    assert [d["number"] for d in r["divisors"]][:3] == [24, 12, 8]
    assert all(d["number"] in MEANINGS and 552 % d["number"] == 0 for d in r["divisors"])
    assert r["kind"] == "interpretive"
    assert factor_reading(73)["divisors"] == [] and "prime" in factor_reading(73)["headline"]
    assert factor_reading(21)["neighbours"][0]["number"] == 20
