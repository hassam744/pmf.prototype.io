# Ancient Word Research – prototype

Search an English, Hebrew or Greek word and get:

1. every Hebrew and Greek equivalent in the knowledge base, each shown separately with its definitions and sources
2. a letter-by-letter numerical value for each original-language word (standard system, plus Bullinger's 500–900 Hebrew finals and ordinal values)
3. E. W. Bullinger's *Number in Scripture* on that total: the exact chapter, related numbers the book documents (with the quoted sentence and page), mentions, and words Bullinger himself gives that value.

The app never generates a translation or a meaning. Everything shown comes from MongoDB, and each item carries its source, page and URL.

## Layout

```
config.py            env settings (credentials only from .env)
db.py                Mongo connection + index definitions (only place a MongoClient is made)
core/textnorm.py     language detection, search-key normalisation
core/calc.py         numerical calculation engine
core/search.py       multilingual search + translation mapping
core/significance.py exact / related / mention lookup
ingest/              extractors (one per source), loader, CLI
  data/alphabets.csv hand-keyed letter values (checked against the Menorah tables + Bullinger pp. 48-49)
  data/relation_reviews.csv  your approve/reject decisions for number relations
api/main.py          FastAPI app (also serves the UI)
web/                 prototype UI (plain HTML/CSS/JS, no build step)
data/processed/      extracted records (JSONL) + manifests: what gets loaded into Atlas
data/sources/        source PDFs
scripts/             check_atlas.py, dev_mock_server.py, review_relations.py
tests/               pytest (calculation golden tests, parser tests)
```

## Run it (Mac)

```bash
cd ~/Desktop/Hassam/PMF
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt   # website only: requirements.txt

python scripts/check_atlas.py          # should print OK
python -m ingest load all              # upserts data/processed/* into Atlas, writes ingestion_logs
python -m ingest validate              # reads sample documents back
uvicorn api.main:app --port 8000       # open http://localhost:8000
```

Re-running `python -m ingest load all` is safe. Unchanged records are skipped, and changed ones are updated in place.

## Re-extracting from the sources (optional)

The processed files are already included. To rebuild them:

```bash
python -m ingest crawl-vines           # ~3,450 pages from studybible.info at about 1 request/second (cached)
python -m ingest extract all           # alphabets, strongs, vines, critical_lexicon, bullinger_nis
python -m ingest load all
```

The Critical Lexicon PDF must be at `data/sources/criticallexiconc00bull.pdf`. *Number in Scripture* is downloaded from archive.org automatically.

## What is in the database (free M0 tier, ~221 MB of 512 MB)

| Collection | Documents | Contents |
|---|---:|---|
| word_knowledge_base | 62,341 | Strong's (14,197), BDB-abridged TBESH (9,345), Abbott-Smith-abridged TBESG (10,847), LSJ (10,846), Vine's (7,725), Critical Lexicon (9,381) |
| word_forms | 74,697 | All 447,743 words of the Hebrew OT and Greek NT, grouped by Strong's number + written form, with every verse reference, glosses, grammar and the form's numerical value |
| bible_verses | 31,219 | Verse text (Hebrew/Greek) and word-by-word English gloss |
| numerical_significance | 119 | Bullinger, *Number in Scripture* |
| alphabet_numerical_values | 136 | Letter values (standard, Bullinger finals, ordinal) |

The per-word layout (`python -m ingest extract stepbible_bible`) needs ~350 MB more and only fits on a paid tier.
`python scripts/smoke_search.py` runs 34 checks (English, Hebrew, Greek, inflected forms, numbers) against the live database.

## Data sources

| Source | Used for | Notes |
|---|---|---|
| STEPBible TAHOT/TAGNT + TBESH/TBESG/TFLSJ (CC BY 4.0) | Every Bible word with Strong's tag and verse; brief + full lexicons | Clone of github.com/STEPBible/STEPBible-Data at `data/raw/stepbible` or `STEPBIBLE_DIR`. |
| Strong's Hebrew & Greek (Open Scriptures JSON) | Hebrew/Greek lexemes, spelling, KJV renderings (English ↔ original mapping) | Strong's text is public domain. The JSON edition is CC-BY-SA, so keep the attribution. |
| Vine's Expository Dictionary (studybible.info) | NT word studies | Gives transliteration + Strong's number only. The Greek spelling is joined from Strong's. |
| Bullinger, *Critical Lexicon and Concordance* (1877) | English headword → Greek words with glosses, with page numbers | Read from the scan's text layer. OCR Greek is matched to Strong's; unmatched entries are `needs_review` and get no value. |
| Bullinger, *Number in Scripture* (1894) | Number significance | Printed page = PDF page − 12. English OCR is reliable; Hebrew/Greek fragments in it are not. |
| Menorah Bible alphabet page + Bullinger pp. 48–49 | Letter values | Image tables transcribed by hand into `ingest/data/alphabets.csv`. |

## Calculation rules

- Hebrew points, cantillation and Greek accents/breathings have no value. They are listed as "non-counted".
- Hebrew final letters count at the base value by default. Bullinger's 500–900 values are shown alongside.
- Greek final ς = 200 (sigma), never 6. Stigma ϛ = 6, koppa ϙ/ϟ = 90, sampi ϡ = 900.
- The Greek iota subscript is not counted and is flagged.
- Any unrecognised character marks the total as incomplete. It is never dropped silently.

## Reviewing number relations

Relations stated in a chapter's opening sentence, or shown by a joint section header (e.g. "EIGHT AND THIRTEEN"), are `source_stated`. Other arithmetic found inside a chapter is `candidate` and is shown in a separate, collapsed list. To approve or reject:

```bash
python scripts/review_relations.py     # -> data/review/relations_to_review.csv
# put approved/rejected in 'decision', copy rows into ingest/data/relation_reviews.csv
python -m ingest extract bullinger_nis && python -m ingest load bullinger_nis
```

## Offline development

`python scripts/dev_mock_server.py` runs the app against an in-memory mongomock database built from `data/processed/`. It is slow to start and only for UI work. `python -m pytest` runs the tests.

## Connection troubleshooting

| Error | Fix |
|---|---|
| `The resolution lifetime expired ... DNS operation timed out` | Your router can't answer DNS SRV lookups. Keep `MONGODB_HOSTS` and `MONGODB_REPLICA_SET` in `.env` (see `.env.example`). The app then connects to the three servers directly. Alternatively, set your Mac's DNS to 1.1.1.1 or 8.8.8.8. |
| `SSL handshake failed ... TLSV1_ALERT_INTERNAL_ERROR` | Atlas is refusing your IP address: Atlas → Network Access → Add IP Address. |
| `over your space quota` | The free M0 cluster is full (512 MB). Reads still work; writes are blocked. |

## Deploying a public demo (free)

The web app needs only `api/`, `core/`, `web/`, `config.py` and `db.py`. The ingestion data stays out of the repository (see `.gitignore`).

1. **Push the code to GitHub** (from this folder):
   ```bash
   git init && git add . && git commit -m "Ancient Word Research prototype"
   git branch -M main && git remote add origin https://github.com/<you>/ancient-word-research.git && git push -u origin main
   ```
2. **Atlas:**
   - Database Access → add a user with only the *read* role on `ancient_word_research`, for the public app.
   - Network Access → add `0.0.0.0/0`, because free hosts have no fixed IP. The read-only user limits what that exposes.
3. **Render (free):** New → Blueprint → choose the repo. `render.yaml` sets up everything. Enter `MONGODB_USERNAME` and `MONGODB_PASSWORD` (the read-only user) when prompted. The app is served at `https://<name>.onrender.com`.
4. **Other options:** the `Dockerfile` works on Koyeb or Hugging Face Spaces (Docker Space). The `Procfile` works on Railway-style hosts.
# pmf_prototype.io
# pmf_prototype.io
# pmf.prototype.io

## One-search analysis (`/api/analyze`)

A search for a word (e.g. *Gentile*) produces one explanation, built from stored facts only. No language model is used. Every sentence carries an evidence label:

| Label | Meaning |
|---|---|
| Documented | Stated by a source: Strong's, the STEPBible lexicons, Bullinger's *Number in Scripture*, Mahan's *Palmoni*. The page or entry is given. |
| Calculated | Computed here: letter values, alternative methods, factors, rankings. |
| Textual | Counted or quoted from the tagged Hebrew OT / Greek NT (STEPBible TAHOT/TAGNT), with Sefaria and STEPBible links. |
| Interpretive | A hypothesis that combines the above, always worded as such. It is only offered when a source or the meanings support it. |

Steps:
1. **Word:** the most-used translation equivalent in each language, chosen by how often the tagged Bible glosses it with the searched English word.
2. **Value:** standard gematria / isopsephy, plus Mispar Gadol (finals 500–900), ordinal and Mispar Katan (reduced).
3. **Words sharing the value**, in separate tiers: exact, Kolel ±1, same reduced value, same Gadol value. Each match is ranked by:
   - *words the source itself names* (e.g. Bullinger p. 262: "It is the gematria of Eve and of Job");
   - definition overlap (TF-IDF over lexicon definitions, no embeddings);
   - shared English renderings;
   - verses where both words occur.
4. **Bullinger's three tests:**
   - *things mentioned*: groups of N things named in the Bullinger and Mahan chapters, with pages;
   - *occurrences*: how often the word occurs in Scripture, and its factors;
   - *words used for a thing*: how many Hebrew or Greek words the KJV renders by the English term.
5. **Significance:** Bullinger's chapter, the relations it states, Mahan's statements, and arithmetic links. Arithmetic links are labelled as calculated, not as Bullinger's claims.

Storage after this enhancement: about 224 MB (target ≤ 350 MB).
*Foundations of Dispensational Truth* is not yet included; add the PDF to `data/sources/` when available.
Moulton's *Grammar of NT Greek* was reviewed but not ingested: it has no word meanings or number data.

## Top-down (dispensational) counts

The client's feedback was that one English word stands for several Hebrew and Greek words, so a
single Bible-wide meaning cannot match. The analysis therefore also works top down:
dispensation → book → chapter → word.

* `core/dispensations.py`: the boundary table from Bullinger's *Companion Bible*, App. 195 (seven ages and
  how each ends) and App. 198 (text ranges). Verses are tagged by **where the text is written**. Hebrews,
  James–Jude, Philemon and Revelation 1–19 are not placed by the appendices; their placement is this
  application's, and the table says so.
* `ingest/occurrences.py` → collection `lexeme_occurrences` (about 11 MB). Each Strong's number gets every
  occurrence in Bible order. Greek occurrences carry edition flags: **TR** (Scrivener 1894, the KJV's
  Greek) and **NA28**. Hebrew uses the Leningrad text with Qere readings.
* `core/dispensational.py`:
  * counts for the whole Bible, each dispensation, each App. 198 section, each book and each chapter;
  * the first occurrence in the Bible, in each dispensation and in each book;
  * the glosses used in each dispensation;
  * Bullinger's chapter, if any, for every count;
  * a **chance check**. NIS has a chapter for every number from 1 to 15, so small counts always "match".
    The check reports how many counts above 15 land on a chapter number, against the number expected
    by chance.
* API: `/api/dispensations` (the table) and `/api/dispensation/{strongs}` (one word's profile).
  `/api/analyze` now includes `top_down` and per-word `dispensational`.
* Test 2 now uses the edition-exact count: TR for Greek, Leningrad + Qere for Hebrew.

Rebuild:

    python -m ingest extract stepbible_occurrences
    python -m ingest load stepbible_occurrences
