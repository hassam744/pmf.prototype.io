"""Exact and documented related numerical significance (reads MongoDB only, never computes meanings)."""
from __future__ import annotations

from pymongo.database import Database

from db import SIGNIFICANCE, WORDS

RELATION_LABELS = {
    "multiple": "is described as a multiple of",
    "double": "is described as the double of",
    "square": "is described as the square of",
    "cube": "is described as the cube of",
    "combination": "is described as a combination involving",
    "product": "is described as a product involving",
    "sum": "is described as a sum involving",
    "factor_or_term": "is written by Bullinger as a formula containing",
    "treated_together": "is discussed in a joint section with",
}
STATUS_LABELS = {
    "source_stated": "Stated by the source",
    "approved": "Reviewed and approved",
    "candidate": "Unreviewed candidate (found in the text; needs human review)",
    "rejected": "Rejected by reviewer",
}


class SignificanceService:
    def __init__(self, db: Database):
        self.db = db

    def lookup(self, n: int, include_blocks: bool = False, include_candidates: bool = True) -> dict:
        doc = self.db[SIGNIFICANCE].find_one({"number": n, "source.key": "bullinger_nis"}, {"content_hash": 0})
        out: dict = {"number": n, "exact": None, "related": [], "mentions": [], "gematria_examples": [],
                     "addenda": [], "notices": [], "source": None}
        if doc:
            out["source"] = doc.get("source")
            out["ocr_note"] = doc.get("ocr_note")
            if doc.get("has_chapter"):
                blocks = doc.get("explanation_blocks", [])
                out["exact"] = {
                    "title": doc.get("title"),
                    "summary": doc.get("significance_summary"),
                    "excerpt": doc.get("significance_excerpt"),
                    "themes": doc.get("themes", []),
                    "page_range": doc.get("page_range"),
                    "block_count": len(blocks),
                    "first_block": blocks[0] if blocks else None,
                    "explanation_blocks": blocks if include_blocks else None,
                    "match_type": "exact_chapter",
                }
            else:
                out["notices"].append(f"Number in Scripture has no chapter on {n}.")
            for r in doc.get("related", []):
                if r.get("status") == "rejected" or (r.get("status") == "candidate" and not include_candidates):
                    continue
                out["related"].append(self._relation(n, r, direction="outgoing"))
            out["mentions"] = doc.get("mentions", [])[:25]
            out["gematria_examples"] = [g for g in doc.get("gematria_examples", []) if g.get("value") == n]
            out["addenda"] = doc.get("addenda", [])
        else:
            out["notices"].append(f"Number in Scripture has no chapter on {n}, and the number is not "
                                  "referenced in the extracted text.")
        # Reverse relations: other numbers whose documented relations point to n
        for other in self.db[SIGNIFICANCE].find({"related.number": n, "source.key": "bullinger_nis"},
                                                {"number": 1, "title": 1, "related": 1}):
            if other["number"] == n:
                continue
            for r in other.get("related", []):
                if r["number"] != n or r.get("status") == "rejected":
                    continue
                if r.get("status") == "candidate" and not include_candidates:
                    continue
                rel = self._relation(other["number"], r, direction="incoming")
                rel["title"] = other.get("title")
                out["related"].append(rel)
        # De-duplicate: same related number + relation + page seen from both directions
        uniq, seen = [], set()
        for r in out["related"]:
            k = (r["number"], r["relation"], r["printed_page"])
            if k not in seen:
                seen.add(k)
                uniq.append(r)
        out["related"] = uniq
        # Titles + one-line summaries for related numbers that have chapters
        nums = sorted({r["number"] for r in out["related"]})
        info = {d["number"]: d for d in self.db[SIGNIFICANCE].find(
            {"number": {"$in": nums}, "source.key": "bullinger_nis"}, {"number": 1, "title": 1, "has_chapter": 1, "significance_summary": 1,
                                         "significance_excerpt": 1, "page_range": 1})}
        for r in out["related"]:
            d = info.get(r["number"])
            r["related_has_chapter"] = bool(d and d.get("has_chapter"))
            r["related_title"] = d.get("title") if d else None
            r["related_summary"] = (d.get("significance_summary") or {}).get("text") if d else None
            r["related_excerpt"] = (d.get("significance_excerpt") or "")[:240] if d else None
            r["related_page_range"] = d.get("page_range") if d else None
        out["related"].sort(key=lambda r: (r["status"] != "source_stated", r["number"]))
        if not out["exact"] and not out["related"]:
            out["notices"].append("No documented related interpretation either. No meaning is generated.")
        # Second documented source: Mahan, Palmoni (1863)
        pal = self.db[SIGNIFICANCE].find_one({"number": n, "source.key": "palmoni"}, {"content_hash": 0})
        out["palmoni"] = ({"statements": pal.get("statements", []), "passages": pal.get("passages", [])[:6],
                           "sections": pal.get("sections", []), "things_mentioned": pal.get("things_mentioned", []),
                           "source": pal.get("source"), "ocr_note": pal.get("ocr_note")} if pal else None)
        out["things_mentioned"] = {"bullinger": (doc or {}).get("things_mentioned", []),
                                   "palmoni": (pal or {}).get("things_mentioned", [])}
        out["same_value_words"] = list(self.db[WORDS].find(
            {"calc.total": n, "source.key": "strongs"},
            {"_id": 0, "lemma": 1, "transliteration": 1, "strongs": 1, "language": 1, "english_terms": 1}
        ).limit(12))
        return out

    @staticmethod
    def _relation(subject: int, r: dict, direction: str) -> dict:
        return {
            "number": r["number"] if direction == "outgoing" else subject,
            "subject": subject if direction == "outgoing" else None,
            "direction": direction,
            "relation": r["relation"],
            "relation_text": f"{subject} {RELATION_LABELS.get(r['relation'], r['relation'])} {r['number']}",
            "formula": r.get("formula"),
            "evidence_quote": r.get("evidence_quote"),
            "basis": r.get("basis"),
            "printed_page": r.get("printed_page"),
            "pdf_page": r.get("pdf_page"),
            "status": r.get("status"),
            "status_label": STATUS_LABELS.get(r.get("status"), r.get("status")),
        }
