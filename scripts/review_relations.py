"""Export number relations for human review.

    python scripts/review_relations.py            # writes data/review/relations_to_review.csv

Fill the 'decision' column with approved / rejected (and optionally reviewer, note),
append the rows to ingest/data/relation_reviews.csv, then re-run:
    python -m ingest extract bullinger_nis && python -m ingest load bullinger_nis
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
src = ROOT / "data" / "processed" / "bullinger_nis.jsonl"
out_dir = ROOT / "data" / "review"
out_dir.mkdir(parents=True, exist_ok=True)
out = out_dir / "relations_to_review.csv"
with open(src, encoding="utf-8") as f, open(out, "w", newline="", encoding="utf-8") as g:
    w = csv.writer(g)
    w.writerow(["number", "related_number", "relation", "printed_page", "current_status", "formula",
                "evidence_quote", "decision", "reviewer", "note"])
    n = 0
    for line in f:
        d = json.loads(line)["doc"]
        for r in d.get("related", []):
            w.writerow([d["number"], r["number"], r["relation"], r.get("printed_page"), r.get("status"),
                        r.get("formula"), r.get("evidence_quote"), "", "", ""])
            n += 1
print(f"wrote {n} relations to {out}", file=sys.stderr)
