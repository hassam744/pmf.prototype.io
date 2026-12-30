"""Database access. The only module that creates a MongoClient."""
from __future__ import annotations

import logging
from functools import lru_cache

from pymongo import ASCENDING, DESCENDING, TEXT, IndexModel, MongoClient
from pymongo.database import Database

from config import mongo_settings

log = logging.getLogger(__name__)

WORDS = "word_knowledge_base"
ALPHABET = "alphabet_numerical_values"
SIGNIFICANCE = "numerical_significance"
LOGS = "ingestion_logs"
OCCURRENCES = "word_occurrences"   # per-word layout (only on clusters with room for it)
FORMS = "word_forms"
TERMS = "term_stats"
VERSES = "bible_verses"
LEXOCC = "lexeme_occurrences"   # per-Strong's occurrence lists (dispensational counts)

_override: Database | None = None


def set_database(db: Database | None) -> None:
    """Inject a database (used by tests with mongomock)."""
    global _override
    _override = db
    get_db.cache_clear()


@lru_cache(maxsize=1)
def get_db() -> Database:
    if _override is not None:
        return _override
    s = mongo_settings()
    client = MongoClient(s.uri(), serverSelectionTimeoutMS=15000)
    client.admin.command("ping")
    log.info("Connected to MongoDB %s", s.describe())
    return client[s.database]


# NOTE on the text index: MongoDB treats a document field called `language` as the text-search
# language of that document ("language override"). Our records use language = 'hbo' / 'grc',
# which MongoDB rejects (error 17262). The override is therefore pointed at a field we never set.
TEXT_OPTS = {"default_language": "english", "language_override": "text_search_language"}

INDEXES: dict[str, list[IndexModel]] = {
    WORDS: [
        IndexModel([("english_terms_norm", ASCENDING)], name="english_terms"),
        IndexModel([("english_terms_stem", ASCENDING)], name="english_stems"),
        IndexModel([("language", ASCENDING), ("lemma_key", ASCENDING)], name="lang_lemma_key"),
        IndexModel([("strongs", ASCENDING)], name="strongs"),
        IndexModel([("calc.total", ASCENDING)], name="calc_total"),
        IndexModel([("calc_alt.katan", ASCENDING)], name="calc_katan", sparse=True),
        IndexModel([("calc_alt.gadol", ASCENDING)], name="calc_gadol", sparse=True),
        IndexModel([("source.key", ASCENDING)], name="source_key"),
        IndexModel([("transliteration_key", ASCENDING)], name="translit_key"),
        IndexModel([("transliteration", TEXT), ("english_terms", TEXT), ("headword", TEXT)],
                   name="text_fallback_v2", **TEXT_OPTS),
    ],
    ALPHABET: [IndexModel([("language", ASCENDING), ("character", ASCENDING), ("system", ASCENDING)],
                          name="lang_char_system", unique=True)],
    SIGNIFICANCE: [
        IndexModel([("number", ASCENDING), ("source.key", ASCENDING)], name="number_source", unique=True),
        IndexModel([("related.number", ASCENDING)], name="related_number"),
    ],
    FORMS: [
        IndexModel([("strongs", ASCENDING), ("count", DESCENDING)], name="strongs_count"),
        IndexModel([("language", ASCENDING), ("key", ASCENDING)], name="lang_key"),
        IndexModel([("calc.total", ASCENDING)], name="calc_total"),
    ],
    VERSES: [IndexModel([("order", ASCENDING)], name="order")],
    LOGS: [IndexModel([("source", ASCENDING), ("started_at", DESCENDING)], name="source_started")],
}
OBSOLETE = {WORDS: ["text_fallback", "mentions_number"], SIGNIFICANCE: ["mentions_number", "number"]}


def ensure_indexes(db: Database) -> list[str]:
    report = []
    for coll, names in OBSOLETE.items():
        existing = set(db[coll].index_information())
        for n in names:
            if n in existing:
                db[coll].drop_index(n)
                report.append(f"{coll}: dropped obsolete index {n}")
    for coll, models in INDEXES.items():
        try:
            created = db[coll].create_indexes(models)
            report.append(f"{coll}: {', '.join(created)}")
        except NotImplementedError:  # mongomock: text indexes unsupported
            for m in models:
                try:
                    db[coll].create_indexes([m])
                except NotImplementedError:
                    pass
    return report
