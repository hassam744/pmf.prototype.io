"""Alphabet numerical values: hand-keyed CSV -> alphabet_numerical_values."""
from __future__ import annotations

from pathlib import Path

from core.calc import alphabet_rows_from_csv
from ingest.common import SOURCES, JsonlWriter, file_sha256

CSV = Path(__file__).parent / "data" / "alphabets.csv"


def extract() -> dict:
    w = JsonlWriter("alphabets")
    for row in alphabet_rows_from_csv(CSV):
        menorah, bullinger = SOURCES["alphabets"]["references"]
        if row["system"] == "bullinger_1894_finals":
            refs = [bullinger]
        elif row["system"].endswith("ordinal"):
            refs = [menorah]
        else:  # standard values: shown in both the Menorah tables and Bullinger pp. 48-49
            refs = [menorah, bullinger]
        row["source"] = {"key": "alphabets", "references": refs}
        w.write("alphabet_numerical_values", row)
    return w.close(source_version=f"alphabets.csv sha256:{file_sha256(CSV)[:16]}")
