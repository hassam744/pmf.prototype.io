"""Run the app against an in-memory mongomock database loaded from data/processed.

For offline development and UI checks only; production uses Atlas.
    python scripts/dev_mock_server.py [--port 8000]
"""
import argparse
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
warnings.filterwarnings("ignore")

import mongomock  # noqa: E402
import uvicorn  # noqa: E402

import db  # noqa: E402
from ingest.loader import ORDER, load_source  # noqa: E402


def build_mock():
    client = mongomock.MongoClient()
    mdb = client["ancient_word_research"]
    db.set_database(mdb)
    for s in ORDER:
        if (Path(__file__).resolve().parents[1] / "data" / "processed" / f"{s}.jsonl").exists():
            r = load_source(mdb, s)
            print(s, r["counts"])
    for coll, field in (("word_knowledge_base", "english_terms_norm"), ("word_knowledge_base", "lemma_key"),
                        ("word_knowledge_base", "transliteration_key"), ("numerical_significance", "number")):
        mdb[coll].create_index(field)
    return mdb


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    build_mock()
    from api.main import app
    uvicorn.run(app, host="127.0.0.1", port=a.port)
