"""STEPBible data (Tyndale House, CC BY 4.0) -> MongoDB.

Two extractors:

  stepbible_lexicons -> word_knowledge_base
      TBESH  Hebrew brief lexicon (abridged Brown-Driver-Briggs, Extended Strong's)
      TBESG  Greek brief lexicon (abridged Abbott-Smith / Middle Liddell)
      TFLSJ  full Liddell-Scott-Jones entries for every Greek word of the Bible

  stepbible_bible -> word_occurrences + bible_verses
      TAHOT  every word of the Hebrew OT (Leningrad Codex), tagged with Strong's, gloss, grammar
      TAGNT  every word of the Greek NT (NA28/TR/Byz amalgamated), tagged likewise

Every occurrence carries its verse reference and the numerical value of the word as it
is written in that verse (inflected form, prefixes included), computed with the same
engine and alphabet table as everything else.

Source repository: https://github.com/STEPBible/STEPBible-Data  (set STEPBIBLE_DIR or put a
clone at data/raw/stepbible).
"""
from __future__ import annotations

import html as htmlmod
import os
import re
import subprocess
from pathlib import Path

from config import RAW_DIR
from core.calc import Calculator, alphabet_rows_from_csv
from core.textnorm import (english_key, english_stem, greek_letters, hebrew_letters, lemma_key,
                           translit_key)
from ingest.alphabets import CSV as ALPHABET_CSV
from ingest.common import JsonlWriter

REPO = "https://github.com/STEPBible/STEPBible-Data"
LICENSE = "CC BY 4.0 – STEPBible.org / Tyndale House, Cambridge"
LEX_FILES = {
    "tbesh": ("TBESH - Translators Brief lexicon of Extended Strongs for Hebrew", "hbo",
              "TBESH – Translators Brief lexicon of Extended Strong's for Hebrew (abridged Brown-Driver-Briggs)"),
    "tbesg": ("TBESG - Translators Brief lexicon of Extended Strongs for Greek", "grc",
              "TBESG – Translators Brief lexicon of Extended Strong's for Greek (abridged Abbott-Smith)"),
    "tflsj": ("TFLSJ  0-5624 - Translators Formatted full LSJ Bible lexicon", "grc",
              "TFLSJ – Liddell-Scott-Jones Greek-English Lexicon (full entries for Bible words)"),
    "tflsj_extra": ("TFLSJ extra - Translators Formatted full LSJ Bible lexicon", "grc",
                    "TFLSJ – Liddell-Scott-Jones Greek-English Lexicon (additional words)"),
}
REF = re.compile(r"^([1-3]?[A-Za-z]{2,3})\.(\d+)\.(\d+)(?:[({\[](\d+)\.(\d+)[)}\]])?#(\d+)(?:=(\S+))?$")
STRONG = re.compile(r"([HG])0*(\d+)([A-Za-z]?)")


def repo_dir() -> Path:
    d = Path(os.getenv("STEPBIBLE_DIR", RAW_DIR / "stepbible"))
    if not (d / "Lexicons").exists():
        d.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "--depth", "1", REPO, str(d)], check=True,
                       env={**os.environ, "GIT_LFS_SKIP_SMUDGE": "1"})
    return d


def repo_version(d: Path) -> str:
    try:
        return subprocess.check_output(["git", "-C", str(d), "rev-parse", "--short", "HEAD"]).decode().strip()
    except Exception:
        return "unknown"


def norm_strong(s: str) -> tuple[str | None, str | None]:
    """'H0157G' -> ('H157', 'H0157G');  'G2424G' -> ('G2424', 'G2424G')."""
    m = STRONG.search(s or "")
    if not m:
        return None, None
    return f"{m.group(1)}{int(m.group(2))}", m.group(0)


def clean_html(s: str) -> str:
    s = re.sub(r"<\s*br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"<a [^>]*title=\"([^\"]*)\"[^>]*>(.*?)</a>", r"\2 [\1]", s)   # LSJ citations
    s = re.sub(r"<[^>]+>", "", s)
    s = htmlmod.unescape(s).replace("__", "")
    s = re.sub(r"[ \t]+", " ", s)
    return re.sub(r"\n\s*\n+", "\n", s).strip()


def gloss_terms(gloss: str) -> list[str]:
    out = []
    for part in re.split(r"[:;,/]|\bor\b", gloss or ""):
        t = english_key(re.sub(r"\(.*?\)|\[.*?\]", "", part))
        t = re.sub(r"^(to|a|an|the|be)\s+", "", t)
        if t and len(t) > 1 and len(t.split()) <= 4 and t not in out:
            out.append(t)
    return out


# ------------------------------------------------------------------------------------------------
def extract_lexicons() -> dict:
    d = repo_dir()
    calc = Calculator(alphabet_rows_from_csv(ALPHABET_CSV))
    w = JsonlWriter("stepbible_lexicons")
    for key, (prefix, lang, name) in LEX_FILES.items():
        files = list((d / "Lexicons").glob(prefix + "*"))
        if not files:
            w.warn(key, "fetch", "lexicon file not found")
            continue
        with open(files[0], encoding="utf-8") as f:
            for line in f:
                if not re.match(r"^[HG]\d{4}", line):
                    continue
                cols = line.rstrip("\n").split("\t")
                if len(cols) < 8:
                    continue
                estrong, _dstrong, ustrong, lemma, translit, morph, gloss, meaning = cols[:8]
                ext = estrong.strip()
                base, _ = norm_strong(ext)
                _id = f"{key}:{ext}"
                if _id in w.ids:
                    continue
                lemma = lemma.strip()
                letters = hebrew_letters(lemma) if lang == "hbo" else greek_letters(lemma)
                terms = gloss_terms(gloss)
                doc = {
                    "_id": _id,
                    "record_type": "lexicon_entry",
                    "language": lang,
                    "strongs": base,
                    "strongs_extended": ext,
                    "lemma": lemma or None,
                    "lemma_letters": letters or None,
                    "lemma_key": lemma_key(lemma, lang) if lemma else None,
                    "transliteration": translit.strip(),
                    "transliteration_key": translit_key(translit),
                    "part_of_speech": morph.strip(),
                    "headword": None,
                    "english_terms": terms,
                    "english_terms_norm": terms,
                    "english_terms_stem": sorted({english_stem(t) for t in terms if " " not in t}),
                    "primary_terms": terms[:2],
                    "senses": [{"label": ext, "definition": clean_html(meaning)[:20000],
                                "explanation": None, "gloss": gloss.strip(), "references": []}],
                    "characters": list(letters),
                    "source": {"key": key, "name": name, "url": REPO, "entry_label": ext, "license": LICENSE,
                               "page": None},
                    "status": "verified",
                }
                if letters:
                    c = calc.calculate(lemma, lang)
                    doc["calc"] = {"system": c.system, "total": c.total, "complete": c.complete, "flags": c.flags}
                else:
                    doc["calc"] = None
                w.write("word_knowledge_base", doc)
    return w.close(source_version=f"STEPBible-Data git {repo_version(d)}")


# ------------------------------------------------------------------------------------------------
def _bible_files(d: Path) -> list[tuple[str, Path]]:
    folder = d / "Translators Amalgamated OT+NT"
    order = ["TAHOT Gen-Deu", "TAHOT Jos-Est", "TAHOT Job-Sng", "TAHOT Isa-Mal", "TAGNT Mat-Jhn", "TAGNT Act-Rev"]
    out = []
    for o in order:
        f = list(folder.glob(o + "*.txt"))
        if f:
            out.append(("hbo" if o.startswith("TAHOT") else "grc", f[0]))
    return out


def _hebrew_lemma(expanded: str, main_ext: str | None) -> str | None:
    # 'H9003=ב=in/{H7225G=רֵאשִׁית=: beginning»first:1_beginning}'
    for m in re.finditer(r"\{?([HG]\d{4}[A-Za-z]?)=([^=]+)=", expanded or ""):
        if main_ext and m.group(1) == main_ext:
            return m.group(2)
    return None


def extract_bible() -> dict:
    d = repo_dir()
    calc = Calculator(alphabet_rows_from_csv(ALPHABET_CSV))
    w = JsonlWriter("stepbible_bible")
    book_order: dict[str, int] = {}
    verses: dict[str, dict] = {}
    seq = 0
    for lang, path in _bible_files(d):
        with open(path, encoding="utf-8") as f:
            for line in f:
                if not re.match(r"^[1-3]?[A-Za-z]{2,3}\.\d+\.\d+", line):
                    continue
                cols = line.rstrip("\n").split("\t")
                m = REF.match(cols[0].strip())
                if not m:
                    w.warn(cols[0][:40], "parse", "unrecognised reference")
                    continue
                book, ch, vs, alt_ch, alt_vs, wn, ttype = m.groups()
                book_order.setdefault(book, len(book_order) + 1)
                ref = f"{book}.{ch}.{vs}"
                seq += 1
                order = book_order[book] * 10_000_000 + int(ch) * 10_000 + int(vs) * 10 + 0
                if lang == "hbo":
                    raw, translit, english, dstrongs, grammar = cols[1], cols[2], cols[3], cols[4], cols[5]
                    expanded = cols[11] if len(cols) > 11 else ""
                    # '\' starts punctuation / paragraph markers / notes (maqaf, sof pasuq, paseq, פ ס): not letters of the word
                    word_part = raw.split("\\")[0]
                    text = word_part.replace("/", "").strip()
                    mm = re.search(r"\{([HG]\d{4}[A-Za-z]?)\}", dstrongs)
                    main_ext = mm.group(1) if mm else None
                    strongs, strongs_ext = norm_strong(main_ext or "")
                    all_strongs = [norm_strong(s)[0] for s in re.findall(r"[HG]\d{4}[A-Za-z]?", dstrongs)]
                    lemma = _hebrew_lemma(expanded, main_ext)
                    editions = None
                    segments = [x for x in word_part.split("/") if x]
                else:
                    form = cols[1]
                    fm = re.match(r"^(.*?)\s*\((.*)\)\s*$", form)
                    text, translit = (fm.group(1), fm.group(2)) if fm else (form, "")
                    english = cols[2]
                    sg = cols[3].split("=")
                    strongs, strongs_ext = norm_strong(sg[0])
                    grammar = sg[1] if len(sg) > 1 else None
                    all_strongs = [strongs] if strongs else []
                    lemma = cols[4].split("=")[0].strip() if len(cols) > 4 else None
                    editions = cols[5].split("+") if len(cols) > 5 and cols[5] else None
                    segments = None
                c = calc.calculate(text, lang)
                letters = hebrew_letters(text) if lang == "hbo" else greek_letters(text)
                doc = {
                    "_id": cols[0].strip(),   # e.g. 'Num.26.1(25.19)#01=L' – unique per tagged line
                    "ref": ref, "book": book, "chapter": int(ch), "verse": int(vs), "word": int(wn),
                    "order": order, "seq": seq,
                    "alt_ref": f"{book}.{alt_ch}.{alt_vs}" if alt_ch else None,
                    "testament": "OT" if lang == "hbo" else "NT",
                    "language": lang,
                    "text": text,
                    "key": lemma_key(text, lang),
                    "segments": segments if segments and len(segments) > 1 else None,
                    "transliteration": translit.strip(), "english": english.strip(),
                    "strongs": strongs, "strongs_extended": strongs_ext,
                    "strongs_all": [x for x in all_strongs if x] if len(all_strongs) > 1 else None,
                    "lemma": lemma, "grammar": grammar, "text_type": ttype,
                    "editions": "+".join(editions) if editions else None,
                    "calc": {"total": c.total, "complete": c.complete, **({"flags": c.flags} if c.flags else {})},
                    "src": "TAHOT" if lang == "hbo" else "TAGNT",
                }
                doc = {k: v for k, v in doc.items() if v is not None}
                if not c.complete:
                    w.warn(doc["_id"], "calc", f"{c.flags}")
                w.write("word_occurrences", doc)
                v = verses.setdefault(ref, {"_id": ref, "ref": ref, "book": book, "chapter": int(ch),
                                            "verse": int(vs), "order": order, "language": lang,
                                            "testament": doc["testament"], "words": [], "english": [],
                                            "source": {"key": "stepbible_bible", "url": REPO, "license": LICENSE}})
                # Main reading only in the verse text (Leningrad for OT; words in NA28 or TR for NT)
                if lang == "hbo" and ttype in (None, "L", "Q") or lang == "grc" and ttype and "N" in ttype:
                    v["words"].append(raw.split("\\")[0].replace("/", "") if lang == "hbo" else text)
                    v["english"].append(english.strip())
    for ref, v in verses.items():
        v["text"] = " ".join(v.pop("words"))
        v["english_gloss"] = " ".join(x for x in v.pop("english") if x)
        w.write("bible_verses", v)
    return w.close(source_version=f"STEPBible-Data git {repo_version(d)}",
                   extra={"books": list(book_order)})


def extract() -> dict:  # used by `python -m ingest extract stepbible`
    a = extract_lexicons()
    b = extract_bible()
    return {"counts": {**a["counts"], **{k: v for k, v in b["counts"].items()}},
            "warning_count": a["warning_count"] + b["warning_count"]}


# ------------------------------------------------------------------------------------------------
# Compact layout (fits the Atlas free tier): one document per (Strong's number, written form)
# instead of one per word. Every verse reference is kept in `refs`; per-word grammar and gloss
# variants are kept as small distinct lists. Verse texts + word-by-word gloss go to bible_verses.
# ------------------------------------------------------------------------------------------------
CANTILLATION = re.compile(r"[֑-ֽ֯]")   # accents + meteg: no effect on letters or vowels
GRC_PUNCT = re.compile(r"[,.;:·\u0387\u037e?!\"“”‘()\[\]⸀⸁⸂⸃—–]")   # punctuation printed next to Greek words


def extract_bible_compact() -> dict:
    from collections import Counter

    d = repo_dir()
    calc = Calculator(alphabet_rows_from_csv(ALPHABET_CSV))
    w = JsonlWriter("stepbible_forms")
    book_order: dict[str, int] = {}
    groups: dict[str, dict] = {}
    verses: dict[str, dict] = {}
    words = 0
    for lang, path in _bible_files(d):
        with open(path, encoding="utf-8") as f:
            for line in f:
                if not re.match(r"^[1-3]?[A-Za-z]{2,3}\.\d+\.\d+", line):
                    continue
                cols = line.rstrip("\n").split("\t")
                m = REF.match(cols[0].strip())
                if not m:
                    w.warn(cols[0][:40], "parse", "unrecognised reference")
                    continue
                book, ch, vs, alt_ch, alt_vs, wn, ttype = m.groups()
                book_order.setdefault(book, len(book_order) + 1)
                ref = f"{book}.{ch}.{vs}"
                order = book_order[book] * 1_000_000 + int(ch) * 1_000 + int(vs)
                if lang == "hbo":
                    raw, translit, english, dstrongs, grammar = cols[1], cols[2], cols[3], cols[4], cols[5]
                    expanded = cols[11] if len(cols) > 11 else ""
                    word_part = raw.split("\\")[0]
                    text = word_part.replace("/", "").strip()
                    mm = re.search(r"\{([HG]\d{4}[A-Za-z]?)\}", dstrongs)
                    main_ext = mm.group(1) if mm else None
                    strongs, strongs_ext = norm_strong(main_ext or "")
                    lemma = _hebrew_lemma(expanded, main_ext)
                    form = CANTILLATION.sub("", text)
                else:
                    fm = re.match(r"^(.*?)\s*\((.*)\)\s*$", cols[1])
                    text, translit = (fm.group(1), fm.group(2)) if fm else (cols[1], "")
                    english = cols[2]
                    sg = cols[3].split("=")
                    strongs, strongs_ext = norm_strong(sg[0])
                    grammar = sg[1] if len(sg) > 1 else ""
                    lemma = cols[4].split("=")[0].strip() if len(cols) > 4 else None
                    text = GRC_PUNCT.sub("", text).strip()
                    form = text
                words += 1
                v = verses.setdefault(ref, {"_id": ref, "ref": ref, "book": book, "chapter": int(ch),
                                            "verse": int(vs), "order": order, "language": lang,
                                            "words": [], "english": []})
                if lang == "hbo" and ttype in (None, "L", "Q") or lang == "grc" and ttype and "N" in ttype:
                    v["words"].append(word_part.replace("/", "") if lang == "hbo" else text)
                    v["english"].append(english.strip())
                if not strongs or not form:
                    continue
                gid = f"{strongs}|{form}"
                g = groups.get(gid)
                if g is None:
                    c = calc.calculate(form, lang)
                    g = groups[gid] = {
                        "_id": gid, "language": lang, "strongs": strongs, "strongs_extended": strongs_ext,
                        "lemma": lemma, "form": form, "key": lemma_key(form, lang),
                        "calc": {"total": c.total, "complete": c.complete},
                        "first_order": order, "count": 0, "refs": [],
                        "_translit": Counter(), "_english": Counter(), "_grammar": Counter(),
                    }
                g["count"] += 1
                if not g["refs"] or g["refs"][-1] != ref:
                    g["refs"].append(ref)
                g["_translit"][translit.strip()] += 1
                g["_english"][english.strip()] += 1
                g["_grammar"][grammar.strip()] += 1
    for g in groups.values():
        g["transliteration"] = g.pop("_translit").most_common(1)[0][0]
        g["english"] = [e for e, _ in g.pop("_english").most_common(6) if e]
        g["grammar"] = [x for x, _ in g.pop("_grammar").most_common(6) if x]
        w.write("word_forms", g)
    for v in verses.values():
        v["text"] = " ".join(v.pop("words"))
        v["english_gloss"] = " ".join(x for x in v.pop("english") if x)
        w.write("bible_verses", v)
    return w.close(source_version=f"STEPBible-Data git {repo_version(d)}",
                   extra={"words": words, "books": list(book_order)})
