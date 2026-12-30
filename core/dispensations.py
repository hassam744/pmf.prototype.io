"""Dispensation table (E. W. Bullinger, The Companion Bible, Appendices 195 and 198).

Every verse is tagged by WHERE THE TEXT IS WRITTEN, not by the age a prophecy speaks about
(decision recorded with the client: "tag by location").  Appendix 195 names seven ages and says how
each one ends; Appendix 198 ("The Eternal Purpose ... the Dispensational Plan") supplies the text
ranges (Gen 1:1 ... Gen 11:27-Mal 4:6, the Gospels, Acts and the earlier Pauline epistles, the prison
epistles, Rev 20, Rev 21-22).  Where the appendices do not place a book (Hebrews, James-Jude,
Revelation 1-19) the placement below is this application's and is labelled as such.

Verse numbers follow the source text: Hebrew (Leningrad) versification for the Old Testament and
NRSV versification for the New Testament, as in STEPBible TAHOT/TAGNT.
"""
from __future__ import annotations

BOOKS = ["Gen", "Exo", "Lev", "Num", "Deu", "Jos", "Jdg", "Rut", "1Sa", "2Sa", "1Ki", "2Ki", "1Ch", "2Ch", "Ezr",
         "Neh", "Est", "Job", "Psa", "Pro", "Ecc", "Sng", "Isa", "Jer", "Lam", "Ezk", "Dan", "Hos", "Jol", "Amo",
         "Oba", "Jon", "Mic", "Nam", "Hab", "Zep", "Hag", "Zec", "Mal",
         "Mat", "Mrk", "Luk", "Jhn", "Act", "Rom", "1Co", "2Co", "Gal", "Eph", "Php", "Col", "1Th", "2Th", "1Ti",
         "2Ti", "Tit", "Phm", "Heb", "Jas", "1Pe", "2Pe", "1Jn", "2Jn", "3Jn", "Jud", "Rev"]
BOOK_INDEX = {b: i + 1 for i, b in enumerate(BOOKS)}
BOOK_NAMES = dict(zip(BOOKS, [
    "Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy", "Joshua", "Judges", "Ruth", "1 Samuel", "2 Samuel",
    "1 Kings", "2 Kings", "1 Chronicles", "2 Chronicles", "Ezra", "Nehemiah", "Esther", "Job", "Psalms", "Proverbs",
    "Ecclesiastes", "Song of Songs", "Isaiah", "Jeremiah", "Lamentations", "Ezekiel", "Daniel", "Hosea", "Joel", "Amos",
    "Obadiah", "Jonah", "Micah", "Nahum", "Habakkuk", "Zephaniah", "Haggai", "Zechariah", "Malachi",
    "Matthew", "Mark", "Luke", "John", "Acts", "Romans", "1 Corinthians", "2 Corinthians", "Galatians", "Ephesians",
    "Philippians", "Colossians", "1 Thessalonians", "2 Thessalonians", "1 Timothy", "2 Timothy", "Titus", "Philemon",
    "Hebrews", "James", "1 Peter", "2 Peter", "1 John", "2 John", "3 John", "Jude", "Revelation"]))
NT_START = BOOK_INDEX["Mat"]

APP195 = "Bullinger, The Companion Bible, Appendix 195 (The Different Ages and Dispensations)"
APP198 = "Bullinger, The Companion Bible, Appendix 198 (The Eternal Purpose, the Dispensational Plan)"

PRISON = ["Eph", "Php", "Col", "1Ti", "2Ti", "Tit", "Phm"]
EARLIER_EPISTLES = ["Rom", "1Co", "2Co", "Gal", "1Th", "2Th"]
HEB_GENERAL = ["Heb", "Jas", "1Pe", "2Pe", "1Jn", "2Jn", "3Jn", "Jud"]

# Each range: (first book, chapter, verse) .. (last book, chapter, verse), inclusive.
DISPENSATIONS = [
    {"id": "innocence", "n": 1, "name": "Edenic innocence", "ends": "the expulsion from Eden",
     "ranges": [(("Gen", 1, 1), ("Gen", 3, 999))], "text": "Gen 1:1 – 3:24",
     "basis": f"{APP195}; ranges A–D of {APP198} (Gen 1:1 – Gen 3)."},
    {"id": "without_law", "n": 2, "name": "\u201cWithout law\u201d", "ends": "the Flood and the judgment of Babel",
     "ranges": [(("Gen", 4, 1), ("Gen", 11, 26))], "text": "Gen 4:1 – 11:26",
     "basis": f"{APP195}; range E of {APP198} (Gen 4 – 11:26)."},
    {"id": "law", "n": 3, "name": "Under law", "ends": "the rejection of Israel (Acts 28)",
     "ranges": [(("Gen", 11, 27), ("Mal", 999, 999)), (("Mat", 1, 1), ("Act", 999, 999))]
               + [((b, 1, 1), (b, 999, 999)) for b in EARLIER_EPISTLES + HEB_GENERAL],
     "text": "Gen 11:27 – Malachi; the Gospels; Acts; Romans – 2 Thessalonians (except the prison epistles); "
             "Hebrews; James – Jude",
     "basis": f"{APP195}; ranges F, G and H of {APP198}. Hebrews and James – Jude are not named in "
              "App. 198 and are placed here by this application (written before Acts 28)."},
    {"id": "grace", "n": 4, "name": "Grace (the present dispensation)", "ends": "the Day of the Lord",
     "ranges": [((b, 1, 1), (b, 999, 999)) for b in PRISON],
     "text": "Ephesians, Philippians, Colossians, 1 & 2 Timothy, Titus, Philemon",
     "basis": f"{APP195}; range H\u2032 of {APP198} (the prison epistles). Philemon is not named in App. 198 "
              "and is placed here by this application."},
    {"id": "judgment", "n": 5, "name": "Judgment (the Day of the Lord)", "ends": "the destruction of Antichrist",
     "ranges": [(("Rev", 1, 1), ("Rev", 19, 999))], "text": "Revelation 1 – 19",
     "basis": f"{APP195}. Revelation 1 – 19 is placed here by this application (App. 198 lists Rev 20 – 22 only)."},
    {"id": "millennial", "n": 6, "name": "Millennial", "ends": "the destruction of Satan and the great white throne",
     "ranges": [(("Rev", 20, 1), ("Rev", 20, 999))], "text": "Revelation 20",
     "basis": f"{APP195}; ranges D\u2032, C\u2032, B\u2032 of {APP198} (Rev 20:1-3, 4-6, 7-15)."},
    {"id": "eternal", "n": 7, "name": "The eternal state", "ends": "no end",
     "ranges": [(("Rev", 21, 1), ("Rev", 22, 999))], "text": "Revelation 21 – 22",
     "basis": f"{APP195}; range A\u2032 of {APP198} (Rev 21, 22)."},
]
DISP_BY_ID = {d["id"]: d for d in DISPENSATIONS}

# Finer sections inside "Under law" and "Grace", using App. 198's own letters.
SECTIONS = [
    {"id": "F", "name": "Law and Prophets (F: Gen 11:27 – Mal)", "disp": "law",
     "ranges": [(("Gen", 11, 27), ("Mal", 999, 999))]},
    {"id": "G", "name": "The Gospels (G)", "disp": "law", "ranges": [(("Mat", 1, 1), ("Jhn", 999, 999))]},
    {"id": "H", "name": "Acts and the earlier epistles (H)", "disp": "law",
     "ranges": [(("Act", 1, 1), ("Act", 999, 999))] + [((b, 1, 1), (b, 999, 999)) for b in EARLIER_EPISTLES]},
    {"id": "Hx", "name": "Hebrews and the general epistles (placed by this application)", "disp": "law",
     "ranges": [((b, 1, 1), (b, 999, 999)) for b in HEB_GENERAL]},
    {"id": "H'", "name": "The prison epistles (H\u2032)", "disp": "grace",
     "ranges": [((b, 1, 1), (b, 999, 999)) for b in PRISON]},
]


def order_of(book: str, ch: int, vs: int) -> int:
    return BOOK_INDEX[book] * 1_000_000 + ch * 1_000 + vs


def parse_order(order: int) -> tuple[str, int, int]:
    b, rest = divmod(order, 1_000_000)
    ch, vs = divmod(rest, 1_000)
    return BOOKS[b - 1], ch, vs


def ref_of(order: int) -> str:
    b, ch, vs = parse_order(order)
    return f"{b}.{ch}.{vs}"


def _compile(items: list[dict]) -> list[tuple[int, int, str]]:
    spans = []
    for it in items:
        for (b1, c1, v1), (b2, c2, v2) in it["ranges"]:
            spans.append((order_of(b1, c1, v1), order_of(b2, c2, v2), it["id"]))
    spans.sort()
    return spans


_DISP_SPANS = _compile(DISPENSATIONS)
_SECT_SPANS = _compile(SECTIONS)


def _find(spans, order: int) -> str | None:
    for lo, hi, ident in spans:
        if lo <= order <= hi:
            return ident
    return None


def dispensation_of(order: int) -> str | None:
    return _find(_DISP_SPANS, order)


def section_of(order: int) -> str | None:
    return _find(_SECT_SPANS, order)


def table() -> list[dict]:
    """The boundary table as shown to users (no internal range tuples)."""
    return [{k: v for k, v in d.items() if k != "ranges"} for d in DISPENSATIONS]
