"""Search smoke test against the live database (Atlas).

    python scripts/smoke_search.py            # prints a table, writes data/review/search_smoke_report.md

Runs English, Hebrew (pointed / unpointed / inflected), Greek (accented / unaccented),
transliteration and nonsense inputs through the same SearchService the API uses, and
checks known facts (letter totals, Strong's numbers, Bullinger look-ups).
Exit code 1 if any check fails.
"""
from __future__ import annotations

import sys
import time
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
warnings.filterwarnings("ignore")

from core.calc import Calculator  # noqa: E402
from core.search import SearchService, occurrences  # noqa: E402
from core.significance import SignificanceService  # noqa: E402
from db import ALPHABET, get_db  # noqa: E402

# (query, forced language or None, expectations)
CASES = [
    ("love", None, {"has": [("G25", 886), ("G26", 93), ("H157", 8)]}),
    ("peace", None, {"has": [("G1515", 181), ("H7965", 376)]}),
    ("God", None, {"has": [("H430", 86), ("G2316", 284)]}),
    ("word", None, {"has": [("G3056", 373), ("H1697", 206)]}),
    ("faith", None, {"has": [("G4102", 800)]}),
    ("grace", None, {"has": [("G5485", 911), ("H2580", 58)]}),
    ("light", None, {"has": [("G5457", 1500), ("H216", 207)]}),
    ("spirit", None, {"has": [("G4151", 576), ("H7307", 214)]}),
    ("truth", None, {"has": [("G225", 64), ("H571", 441)]}),
    ("beginning", None, {"has": [("H7225", 911), ("G746", 709)]}),
    ("abide", None, {"has": [("G3306", 895)]}),
    ("loved", None, {"min_groups": 1}),                       # stem fallback
    ("אהב", None, {"has": [("H157", 8)]}),                   # unpointed Hebrew
    ("אָהַב", None, {"has": [("H157", 8)]}),                 # pointed Hebrew
    ("שָׁלוֹם", None, {"has": [("H7965", 376)]}),
    ("אֱלֹהִים", None, {"has": [("H430", 86)]}),
    ("יהוה", None, {"has": [("H3068", 26)]}),
    ("בְּרֵאשִׁית", None, {"has": [("H7225", 911)], "inflected": True}),   # prefixed form in Gen 1:1
    ("ἀγάπη", None, {"has": [("G26", 93)]}),
    ("αγαπη", None, {"has": [("G26", 93)]}),                 # unaccented
    ("λόγος", None, {"has": [("G3056", 373)]}),
    ("Ἰησοῦς", None, {"has": [("G2424", 888)]}),
    ("Χριστός", None, {"has": [("G5547", 1480)]}),
    ("πίστις", None, {"has": [("G4102", 800)]}),
    ("ἠγάπησεν", None, {"has": [("G25", 886)], "inflected": True}),        # inflected form (John 3:16)
    ("agape", None, {"suggestion": True}),
    ("xyzzyq", None, {"empty": True}),
]
NUMBERS = [
    (7, {"exact": True}), (14, {"exact": True, "related": [7]}), (13, {"exact": True, "related": [8]}),
    (153, {"exact": True}), (666, {"exact": True}), (888, {"exact": False, "gematria": True}), (886, {"exact": False}),
]


def main() -> int:
    db = get_db()
    calc = Calculator(list(db[ALPHABET].find({})))
    svc = SearchService(db, calc)
    sig = SignificanceService(db)
    lines = ["| Query | Lang | Hebrew | Greek | Top results (Strong's lemma = total) | ms | Check |",
             "|---|---|---:|---:|---|---:|---|"]
    failures = 0
    for q, lang, exp in CASES:
        t = time.time()
        r = svc.search(q, lang)
        ms = int((time.time() - t) * 1000)
        got = {(g.get("strongs"), (g.get("calculation") or {}).get("total")) for g in r["groups"]}
        problems = []
        for strongs, total in exp.get("has", []):
            if (strongs, total) not in got:
                found = [x for x in got if x[0] == strongs]
                problems.append(f"missing {strongs}={total}" + (f" (found {found})" if found else ""))
        if exp.get("min_groups") and len(r["groups"]) < exp["min_groups"]:
            problems.append("no results")
        if exp.get("inflected") and not r.get("inflected_form"):
            problems.append("not resolved as inflected form")
        if exp.get("suggestion") and not r.get("suggestion"):
            problems.append("no transliteration suggestion")
        if exp.get("empty") and r["groups"]:
            problems.append("expected no results")
        top = "; ".join(f"{g.get('strongs') or '-'} {g.get('lemma') or ''} = {(g.get('calculation') or {}).get('total', '–')}"
                        for g in r["groups"][:4])
        ok = "OK" if not problems else "FAIL: " + ", ".join(problems)
        failures += bool(problems)
        c = r.get("counts", {})
        lines.append(f"| {q} | {r['language']} | {c.get('hebrew', 0)} | {c.get('greek', 0)} | {top} | {ms} | {ok} |")
        print(f"{ok:<6} {q:<14} {r['language']:<4} heb={c.get('hebrew', 0):<3} grc={c.get('greek', 0):<3} {ms:>5}ms  {top[:110]}",
              flush=True)

    lines += ["", "| Number | Exact chapter | Related (documented) | Gematria examples | Check |", "|---:|---|---|---|---|"]
    for n, exp in NUMBERS:
        d = sig.lookup(n)
        rel = sorted({x["number"] for x in d["related"] if x["status"] != "candidate"})
        problems = []
        if exp["exact"] != bool(d["exact"]):
            problems.append("exact mismatch")
        for want in exp.get("related", []):
            if want not in rel:
                problems.append(f"missing related {want}")
        if exp.get("gematria") and not d["gematria_examples"]:
            problems.append("no gematria example")
        ok = "OK" if not problems else "FAIL: " + ", ".join(problems)
        failures += bool(problems)
        title = d["exact"]["title"] if d["exact"] else "—"
        gem = ", ".join(g["word_as_printed"] for g in d["gematria_examples"][:3]) or "—"
        lines.append(f"| {n} | {title} | {rel or '—'} | {gem} | {ok} |")
        print(f"{ok:<6} number {n:<6} exact={title:<30} related={rel} gematria={gem}", flush=True)

    # One-search analysis checks (meaning -> value -> matches -> tests -> significance)
    from core.analysis import Analyzer
    an = Analyzer(db, calc)
    ANALYSIS = [
        ("Gentile", "H1471", 19, {"named": {"H2332", "H347"}, "exact_chapter": True}),   # Bullinger p. 262: gematria of Eve and Job
        ("love", "H157", 8, {"exact_chapter": True}),
        ("light", "H216", 207, {}),
        ("peace", "H7965", 376, {}),
        ("God", "H430", 86, {}),
        ("word", "G3056", 373, {}),
    ]
    lines += ["", "| Analysis | Word | Value | Occurrences | Named by source | Narrative kinds | Check |", "|---|---|---:|---:|---|---|---|"]
    for q, want, val, exp in ANALYSIS:
        a = an.analyze(q)
        w = next((x for x in a["words"] if x["strongs"] == want), None)
        problems = []
        if not w:
            problems.append(f"{want} not analysed (got {[x['strongs'] for x in a['words']]})")
        else:
            if w["gematria"]["value"] != val:
                problems.append(f"value {w['gematria']['value']} != {val}")
            named = {r["strongs"] for m in w["matches"] for r in m["top"] if r.get("named_by_source")}
            for s_ in exp.get("named", set()):
                if s_ not in named:
                    problems.append(f"{s_} not marked as named by Bullinger")
            if exp.get("exact_chapter") and not w["significance"].get("exact"):
                problems.append("no exact chapter")
        kinds = sorted({s["kind"] for p in a["narrative"] for s in p["sentences"]})
        ok = "OK" if not problems else "FAIL: " + ", ".join(problems)
        failures += bool(problems)
        lines.append(f"| {q} | {want} | {val} | {w['occurrences']['words'] if w else '–'} | "
                     f"{sorted(named) if w else '–'} | {', '.join(kinds)} | {ok} |")
        print(f"{ok:<6} analyze {q:<8} {want} = {val}  occ={w['occurrences']['words'] if w else '-'}  kinds={kinds}", flush=True)

    # Top-down (dispensational) counts: client's "wisdom" example (Eph 1:17 sophia vs sunesis, epignosis)
    DISP_CASES = [  # strongs, whole count (main edition), {dispensation: count}, first ref in Bible
        ("G4678", 51, {"law": 38, "grace": 9, "judgment": 4}, "Mat.11.19"),
        ("G4907", 7, {"law": 3, "grace": 4}, "Mrk.12.33"),
        ("G1922", 20, {"law": 8, "grace": 12}, "Rom.1.28"),
        ("G1108", 29, {"law": 25, "grace": 4}, "Luk.1.77"),
        ("H2451", 153, {"law": 153}, "Exo.28.3"),
    ]
    lines += ["", "| Top-down | Whole | By dispensation | First | Check |", "|---|---:|---|---|---|"]
    for s_, whole, by, first in DISP_CASES:
        p = an.disp.profile(s_)
        ed = p["editions"][0]["key"]
        got = {r["key"]: r["counts"][ed] for r in p["dispensations"]}
        problems = []
        if p["whole"]["counts"][ed] != whole:
            problems.append(f"whole {p['whole']['counts'][ed]} != {whole}")
        if got != by:
            problems.append(f"by dispensation {got} != {by}")
        if p["whole"]["first"][ed]["ref"] != first:
            problems.append(f"first {p['whole']['first'][ed]['ref']} != {first}")
        ok = "OK" if not problems else "FAIL: " + ", ".join(problems)
        failures += bool(problems)
        lines.append(f"| {s_} | {whole} | {got} | {first} | {ok} |")
        print(f"{ok:<6} top-down {s_} whole={p['whole']['counts'][ed]} {got}", flush=True)
    td = an.analyze("wisdom")["top_down"]
    grace = next((d for d in td["dispensations"] if d["id"] == "grace"), None)
    gw = [w["strongs"] for w in grace["words"]] if grace else []
    ok = "OK" if gw == ["G4678"] else f"FAIL: grace words {gw}"
    failures += ok != "OK"
    lines.append(f"| wisdom (term) | | grace words {gw} | | {ok} |")
    print(f"{ok:<6} top-down term 'wisdom': grace -> {gw}", flush=True)

    o = occurrences(db, "G25", limit=3)
    print(f"OK     occurrences G25: {o['total']} verses / {o['total_words']} words; first: {[r['ref'] for r in o['rows']]}")
    lines += ["", f"Occurrences of G25 (ἀγαπάω): {o['total']}; first {[r['ref'] for r in o['rows']]}"]
    out = ROOT / "data" / "review"
    out.mkdir(parents=True, exist_ok=True)
    (out / "search_smoke_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n{len(CASES) + len(NUMBERS) + len(ANALYSIS) + len(DISP_CASES) + 1} checks, {failures} failed. Report: data/review/search_smoke_report.md")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
