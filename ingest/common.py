"""Shared helpers for extractors: source registry, JSONL output, hashing."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from config import PROCESSED_DIR

SOURCES = {
    "alphabets": {
        "name": "Hebrew and Greek alphabets and numerical values",
        "type": "website+book",
        "references": [
            {"name": "Menorah Bible – Alphabets and numerical values",
             "url": "https://menorah-bible.jimdofree.com/english/structure-of-the-bible/alphabets-and-numerical-values/",
             "note": "Letter/value tables are images; values transcribed by hand and visually checked (22 Hebrew, 27 Greek)."},
            {"name": "E. W. Bullinger, Number in Scripture (1894)", "printed_pages": [48, 49],
             "url": "https://archive.org/details/numberinscriptur0000bull",
             "note": "Source of the alternative final-letter values 500–900."},
        ],
    },
    "strongs": {
        "name": "Strong's Hebrew and Greek Dictionaries",
        "type": "dataset",
        "url": "https://github.com/openscriptures/strongs",
        "license": "Strong's text (1890) public domain; JSON edition © Open Scriptures, CC-BY-SA",
    },
    "vines": {
        "name": "Vine's Expository Dictionary of New Testament Words",
        "type": "website",
        "url": "https://studybible.info/vines/",
    },
    "bullinger_nis": {
        "name": "Number in Scripture (E. W. Bullinger, 1894, Eyre & Spottiswoode)",
        "type": "book_pdf",
        "url": "https://archive.org/details/numberinscriptur0000bull",
        "download": "https://archive.org/download/numberinscriptur0000bull/numberinscriptur0000bull.pdf",
    },
    "stepbible_lexicons": {
        "name": "STEPBible lexicons: TBESH (abridged BDB), TBESG (abridged Abbott-Smith), TFLSJ (Liddell-Scott-Jones)",
        "type": "dataset",
        "url": "https://github.com/STEPBible/STEPBible-Data",
        "license": "CC BY 4.0 – STEPBible.org / Tyndale House, Cambridge",
    },
    "stepbible_bible": {
        "name": "STEPBible tagged Bible: TAHOT (Hebrew OT) and TAGNT (Greek NT), every word with Strong's, gloss, grammar",
        "type": "dataset",
        "url": "https://github.com/STEPBible/STEPBible-Data",
        "license": "CC BY 4.0 – STEPBible.org / Tyndale House, Cambridge",
    },
    "stepbible_forms": {
        "name": "STEPBible tagged Bible (TAHOT Hebrew OT + TAGNT Greek NT), grouped by Strong's number and written form",
        "type": "dataset",
        "url": "https://github.com/STEPBible/STEPBible-Data",
        "license": "CC BY 4.0 – STEPBible.org / Tyndale House, Cambridge",
    },
    "stepbible_occurrences": {
        "name": "STEPBible tagged Bible: every occurrence of each Strong's number, with NA28/TR edition flags (for dispensational counts)",
        "type": "dataset",
        "url": "https://github.com/STEPBible/STEPBible-Data",
        "license": "CC BY 4.0 – STEPBible.org / Tyndale House, Cambridge",
    },
    "semantic": {
        "name": "Semantic index: IDF weights over lexicon definitions (computed)",
        "type": "computed",
        "url": None,
    },
    "palmoni": {
        "name": "Palmoni; or, The Numerals of Scripture (Milo Mahan, 1863)",
        "type": "book_pdf",
        "url": "https://archive.org/details/palmoniornumeral00maha",
        "local_file": "data/sources/palmoni-mahan-1863.pdf",
    },
    "critical_lexicon": {
        "name": "A Critical Lexicon and Concordance to the English and Greek New Testament (E. W. Bullinger, 1877)",
        "type": "book_pdf",
        "url": "https://archive.org/details/criticallexiconc00bull",
        "local_file": "data/sources/criticallexiconc00bull.pdf",
    },
}


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def content_hash(doc: dict) -> str:
    clean = {k: v for k, v in doc.items() if k not in ("content_hash", "ingested_at", "ingest_run_id")}
    blob = json.dumps(clean, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:24]  # change detection only; 96 bits


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class JsonlWriter:
    """Writes processed records as {"collection": ..., "doc": {...}} lines plus a manifest."""

    def __init__(self, source: str):
        self.source = source
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
        self.path = PROCESSED_DIR / f"{source}.jsonl"
        self.tmp = self.path.with_suffix(".jsonl.tmp")
        self.f = open(self.tmp, "w", encoding="utf-8")
        self.counts: dict[str, int] = {}
        self.ids: set[str] = set()
        self.warnings: list[dict] = []

    def write(self, collection: str, doc: dict) -> None:
        if doc["_id"] in self.ids:
            raise ValueError(f"duplicate _id {doc['_id']}")
        self.ids.add(doc["_id"])
        doc["content_hash"] = content_hash(doc)
        self.f.write(json.dumps({"collection": collection, "doc": doc}, ensure_ascii=False) + "\n")
        self.counts[collection] = self.counts.get(collection, 0) + 1

    def warn(self, key: str, stage: str, message: str) -> None:
        self.warnings.append({"key": key, "stage": stage, "message": message})

    def close(self, source_version: str, extra: dict | None = None) -> dict:
        self.f.close()
        self.tmp.replace(self.path)
        manifest = {
            "source": self.source,
            "source_info": SOURCES[self.source],
            "source_version": source_version,
            "extracted_at": now_iso(),
            "counts": self.counts,
            "warnings": self.warnings[:2000],
            "warning_count": len(self.warnings),
            "file_sha256": file_sha256(self.path),
            **(extra or {}),
        }
        (PROCESSED_DIR / f"{self.source}.manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        return manifest
