"""Top-down ("dispensational") counting: dispensation -> book -> chapter -> word.

Answers, for one Hebrew/Greek word or for one English term:
  * how many times the word occurs in the whole Bible, each testament, each dispensation
    (Companion Bible App. 195/198), each section, each book and each chapter;
  * Greek counts separately for Nestle-Aland 28 (critical text) and the Textus Receptus (KJV's text);
  * the first occurrence in the Bible, in each dispensation and in each book;
  * which English glosses the word carries in each dispensation;
  * for every count, whether Bullinger's Number in Scripture has a chapter on that number, plus
    its factors and the documented numbers that divide it;
  * an honest chance baseline: how many of these counts would land on a Bullinger chapter number
    anyway, given how densely his chapters cover small numbers.
Nothing here is generated: counts are textual, factors are calculated, chapter titles are documented.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

from core.dispensations import (BOOK_NAMES, DISPENSATIONS, NT_START, SECTIONS, dispensation_of,
                                parse_order, ref_of, section_of, table)
from core.numbers import factor_string
from core.significance import factor_reading
from db import LEXOCC, VERSES, WORDS

NA, TR = 1, 2
EDITIONS = {"hbo": [("all", "Hebrew (Leningrad text)")],
            "grc": [("tr", "Textus Receptus (KJV's Greek)"), ("na", "Nestle-Aland 28 (critical text)")]}
SECTION_NAMES = {s["id"]: s["name"] for s in SECTIONS}


def _keep(edition: str, bits: int) -> bool:
    return edition == "all" or (edition == "na" and bits & NA) or (edition == "tr" and bits & TR)


def label(order: int) -> str:
    b, c, v = parse_order(order)
    return f"{BOOK_NAMES[b]} {c}:{v}"


class DispensationService:
    def __init__(self, analyzer):
        self.an = analyzer           # core.analysis.Analyzer: Bullinger chapter helpers + db
        self.db = analyzer.db

    # ------------------------------------------------------------ significance of one count
    def chapter_numbers(self) -> set[int]:
        return set(self.an.chapters())

    def sig(self, n: int) -> dict:
        ch = self.an.chapter_ref(n) if n else None
        return {"number": n, "chapter": ch, "factors": factor_string(n) if n > 1 else None,
                "reading": None if ch or not n else factor_reading(n)["headline"],
                "divisors": [{"number": d["number"], "title": d["title"], "quotient": d["quotient"]}
                             for d in self.an.documented_divisors(n)][-4:] if n > 1 else []}

    def chance(self, n: int) -> float:
        """Share of whole numbers near n that have a Bullinger chapter (local density)."""
        if n <= 0:
            return 0.0
        w = max(2, round(n * 0.15))
        lo, hi = max(1, n - w), n + w
        nums = self.chapter_numbers()
        return sum(1 for k in range(lo, hi + 1) if k in nums) / (hi - lo + 1)

    # ------------------------------------------------------------ counting
    def _counts(self, doc: dict, edition: str) -> dict:
        orders = doc.get("o", [])
        bits = doc.get("e") or [0] * len(orders)
        by = {"testament": Counter(), "disp": Counter(), "section": Counter(), "book": Counter(), "chapter": Counter()}
        verses = {k: defaultdict(set) for k in by}
        first: dict[str, dict] = {"disp": {}, "book": {}}
        first_bible = None
        total, total_verses = 0, set()
        for o, b in zip(orders, bits):
            if not _keep(edition, b):
                continue
            book, ch, _vs = parse_order(o)
            keys = {"testament": "NT" if o // 1_000_000 >= NT_START else "OT",
                    "disp": dispensation_of(o) or "?", "section": section_of(o),
                    "book": book, "chapter": f"{book}.{ch}"}
            total += 1
            total_verses.add(o)
            first_bible = first_bible or o
            for k, v in keys.items():
                if v is None:
                    continue
                by[k][v] += 1
                verses[k][v].add(o)
            first["disp"].setdefault(keys["disp"], o)
            first["book"].setdefault(book, o)
        return {"total": total, "verses": len(total_verses), "by": by,
                "verses_by": {k: {kk: len(vv) for kk, vv in v.items()} for k, v in verses.items()},
                "first_bible": first_bible, "first": first}

    def _row(self, key: str, name: str, per_ed: dict, level: str, gloss: list | None = None,
             first_of: dict | None = None) -> dict:
        counts = {ed: c["by"][level].get(key, 0) for ed, c in per_ed.items()} if level else \
            {ed: c["total"] for ed, c in per_ed.items()}
        vcount = {ed: c["verses_by"][level].get(key, 0) for ed, c in per_ed.items()} if level else \
            {ed: c["verses"] for ed, c in per_ed.items()}
        row = {"key": key, "name": name, "counts": counts, "verses": vcount,
               "sig": {str(n): self.sig(n) for n in sorted(set(counts.values())) if n}}
        if gloss is not None:
            row["glosses"] = gloss
        if first_of is not None:
            row["first"] = first_of
        return row

    def _first_rows(self, per_ed: dict, level: str, key: str) -> dict:
        out = {}
        for ed, c in per_ed.items():
            o = c["first"][level].get(key)
            if o:
                out[ed] = {"ref": ref_of(o), "label": label(o)}
        return out

    def profile(self, strongs: str, chapter_limit: int = 20) -> dict | None:
        doc = self.db[LEXOCC].find_one({"_id": strongs})
        if not doc:
            return None
        lang = doc["language"]
        word = self.db[WORDS].find_one({"_id": f"strongs:{strongs}"},
                                       {"lemma": 1, "transliteration": 1, "calc": 1, "english_terms": 1}) or {}
        value = (word.get("calc") or {}).get("total")
        eds = EDITIONS[lang]
        per_ed = {ed: self._counts(doc, ed) for ed, _ in eds}
        g = doc.get("g", {})
        rows_disp = [self._row(d["id"], f'{d["n"]}. {d["name"]}', per_ed, "disp", gloss=g.get(d["id"], [])[:8],
                               first_of=self._first_rows(per_ed, "disp", d["id"]))
                     for d in DISPENSATIONS if any(c["by"]["disp"].get(d["id"]) for c in per_ed.values())]
        rows_sect = [self._row(s["id"], s["name"], per_ed, "section") for s in SECTIONS
                     if any(c["by"]["section"].get(s["id"]) for c in per_ed.values())]
        books = Counter()
        for c in per_ed.values():
            books.update(c["by"]["book"].keys())
        book_order = sorted(books, key=lambda b: min(c["first"]["book"].get(b, 10 ** 12) for c in per_ed.values()))
        rows_book = [self._row(b, BOOK_NAMES[b], per_ed, "book", first_of=self._first_rows(per_ed, "book", b))
                     for b in book_order]
        for r in rows_book:
            o = min((c["first"]["book"].get(r["key"]) or 10 ** 12) for c in per_ed.values())
            r["dispensation"] = dispensation_of(o)
        main = eds[0][0]
        chap = per_ed[main]["by"]["chapter"].most_common(chapter_limit)
        rows_ch = [self._row(k, k.replace(".", " "), per_ed, "chapter") for k, _ in chap if _ > 1]
        rows_test = [self._row(t, {"OT": "Old Testament", "NT": "New Testament"}[t], per_ed, "testament")
                     for t in ("OT", "NT") if any(c["by"]["testament"].get(t) for c in per_ed.values())]
        whole = self._row("bible", "Whole Bible", per_ed, None)
        firsts = {ed: c["first_bible"] for ed, c in per_ed.items() if c["first_bible"]}
        whole["first"] = {ed: {"ref": ref_of(o), "label": label(o)} for ed, o in firsts.items()}
        self._attach_first_text([whole] + rows_disp)
        # A grouping whose count equals its parent's is the same set of occurrences; test it once.
        wn = whole["counts"][main]
        disp_n = {r["key"]: r["counts"][main] for r in rows_disp}
        tested = [whole] + [r for r in rows_test + rows_disp if r["counts"][main] != wn] + \
                 [r for r in rows_book if r["counts"][main] != disp_n.get(r["dispensation"], wn)]
        return {
            "strongs": strongs, "language": lang, "lemma": word.get("lemma"),
            "transliteration": word.get("transliteration"), "value": value,
            "value_sig": self.sig(value) if value else None,
            "editions": [{"key": k, "name": n} for k, n in eds],
            "whole": whole, "testaments": rows_test, "dispensations": rows_disp, "sections": rows_sect,
            "books": rows_book, "chapters": rows_ch,
            "baseline": self.baseline(tested, main),
            "notes": self.notes(lang),
        }

    def _attach_first_text(self, rows: list[dict]) -> None:
        refs = {f["ref"] for r in rows for f in (r.get("first") or {}).values()}
        texts = {v["_id"]: v for v in self.db[VERSES].find({"_id": {"$in": list(refs)}},
                                                          {"text": 1, "english_gloss": 1})}
        for r in rows:
            for f in (r.get("first") or {}).values():
                v = texts.get(f["ref"]) or {}
                f["text"], f["gloss"] = v.get("text"), v.get("english_gloss")

    def baseline(self, rows: list[dict], edition: str) -> dict:
        nums = self.chapter_numbers()
        counts = [r["counts"].get(edition, 0) for r in rows if r["counts"].get(edition, 0) > 0]
        hits = [n for n in counts if n in nums]
        expected = sum(self.chance(n) for n in counts)
        big = [n for n in counts if n > 15]
        return {"edition": edition, "groupings": len(counts), "hits": len(hits), "expected_by_chance": round(expected, 1),
                "hits_above_15": len([n for n in hits if n > 15]), "groupings_above_15": len(big),
                "expected_above_15": round(sum(self.chance(n) for n in big), 1),
                "explanation": ("Number in Scripture has a chapter on every number from 1 to 15, so any count of 15 "
                                "or less always 'matches'. Only counts above 15 are informative; compare the hits "
                                "there with the number expected by chance (the share of nearby numbers that have a "
                                "chapter, summed over the counts tested).")}

    @staticmethod
    def notes(lang: str) -> list[str]:
        out = ["Verses are placed in a dispensation by where the text is written, not by the age a prophecy "
               "speaks about (Companion Bible App. 195/198).",
               "Counts are words, not verses; a verse with the word twice counts twice. Verse counts are shown beside them."]
        if lang == "grc":
            out.append("Greek counts are given for the Textus Receptus (Scrivener 1894, the text behind the KJV, which "
                       "Bullinger used) and for Nestle-Aland 28. Where they differ the editions disagree about the text.")
        else:
            out.append("Hebrew counts use the Leningrad Codex with Qere readings; the Ketiv-only spellings are not counted.")
        out.append("Glosses are STEPBible's English for each occurrence; they follow the KJV's wording closely but are not the KJV.")
        return out

    # ------------------------------------------------------------ English term, top down
    def term_profile(self, term: str, candidates: list[str]) -> dict:
        """For each dispensation: which Hebrew/Greek words are glossed with `term` there, how often."""
        rx = re.compile(rf"\b{re.escape(term.lower())}", re.I)
        docs = list(self.db[LEXOCC].find({"_id": {"$in": candidates}}, {"o": 0, "e": 0}))
        words = {w["strongs"]: w for w in self.db[WORDS].find(
            {"_id": {"$in": [f"strongs:{d['_id']}" for d in docs]}},
            {"strongs": 1, "lemma": 1, "transliteration": 1, "calc": 1})}
        per_disp = []
        for d in DISPENSATIONS:
            items = []
            for doc in docs:
                gl = doc.get("g", {}).get(d["id"], [])
                hit = sum(c for t, c in gl if rx.search(t))
                if not hit:
                    continue
                w = words.get(doc["_id"], {})
                val = (w.get("calc") or {}).get("total")
                items.append({"strongs": doc["_id"], "language": doc["language"], "lemma": w.get("lemma"),
                              "transliteration": w.get("transliteration"), "value": val,
                              "value_chapter": self.an.chapter_ref(val) if val else None,
                              "glossed_term": hit, "glossed_sig": self.sig(hit),
                              "all_in_disp": sum(c for _, c in gl)})
            if not items:
                continue
            items.sort(key=lambda x: -x["glossed_term"])
            total = sum(i["glossed_term"] for i in items)
            per_disp.append({"id": d["id"], "name": f'{d["n"]}. {d["name"]}', "text": d["text"],
                             "words": items, "distinct_words": len(items), "distinct_sig": self.sig(len(items)),
                             "total_glossed": total, "total_sig": self.sig(total)})
        return {"term": term, "dispensations": per_disp,
                "note": ("Counts of the English term are occurrences whose STEPBible gloss contains the term "
                         "(TR and NA28 readings together for Greek). The per-word profiles below give edition-exact counts.")}

    @staticmethod
    def boundary_table() -> list[dict]:
        return table()
