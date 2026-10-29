# RAEJ Architecture

How the RAEJ system is laid out, what each piece is for, and what is
actually implemented today. For working rules and decisions already made,
see [AGENTS.md](AGENTS.md). The code is the source of truth; if this file and
the code disagree, trust the code and fix this file.

## 1. What the system does

RAEJ translates between English and a low-resource or constructed language
(MVP: **Yopowi**) in either direction, using only a dictionary and a grammar
reference. There is no parallel corpus and no fine-tuning.

The core experiment compares two ways of giving the LLM the language:

- **Full-context baseline:** every grammar rule (and the dictionary) goes in the prompt.
- **RAG:** only the retrieved dictionary senses and the relevant grammar rules go in the prompt.

The user picks the source and target language explicitly. There is no
language auto-detection.

## 2. Implementation status

| Area | Path | Status |
| --- | --- | --- |
| Postgres schema | `db/postgres_schema.sql`, `db/analytics_schema.sql` | **Done** |
| Schema init script | `db/init_db.py` | **Done**, tested |
| LM Studio connection CLI | `app/llm/lmstudio_cli.py` | **Done**, tested |
| English lemmatizer (spaCy) | `app/nlp/lemmatizer.py` | **Done**, tested |
| Grammar service | `app/services/grammar_service.py` | Contract + SQL documented, bodies stubbed |
| Dictionary service | `app/services/dictionary_service.py` | `search_by_word` **done** (exact SQL match on `gloss_norm`); `get_entry_by_id` stub |
| Vector service | `app/services/vector_service.py` | Stub |
| LLM client | `app/llm/base.py`, `client.py` | **Done** (SCRUM-89): one OpenAI-compatible client for LM Studio, Ollama and OpenAI |
| Controller (router, parsers, translator, fallback) | `app/controller/` | Stub |
| Health checks | `app/main.py`, `app/db.py` | **Done**, tested: `/health` (liveness), `/health/db` (runs `SELECT version()`, 503 if Postgres is down) |
| Web UI | `app/web/` | **Single-word demo:** pick one of 15 English words, `POST /translate` shows its Yopowi matches and the SQL that ran (no LLM) |
| Ingestion pipeline | `app/ingestion/` | Dictionary CSV → `lang`, `lexeme`, `sense` **done** (`load_dictionary.py`, `split_senses`, `normalize_gloss`); derivations, supplement, grammar, embeddings stubbed |
| Evaluation (E1/E2/E3) | `evaluation/` | Stub; gold set empty |
| Gold-set draft builder | `build_gold.py` | Standalone script (plain Python, reads `YopowiDictionary.csv`) |

"Stub" means the signature and docstring are in place and the body raises
`NotImplementedError`. The docstrings are the contract.

## 3. Runtime request flow (target design)

```text
Web UI  (source text, source lang, target lang)
   │
   ▼
Direction Router            plain if/else on source_lang, no LLM
   │
   ├── English source ───► English Parser (spaCy lemmas + POS)
   │                          │
   │                          ▼
   │                     Dictionary lookup ──miss──► Vector search ──miss──► Fallback
   │
   └── Foreign source ───► Foreign Parser (LLM)
                              │  asks Grammar service for morphology
                              ▼
                         Dictionary lookup ──miss──► Fallback
   │
   ▼
Main Translator (LLM)
   inputs: source text, direction flag, dictionary entries, grammar rules
   │
   ▼
Web UI  (translated text, or an explicit fallback result)
```

| Step | Module | Notes |
| --- | --- | --- |
| Web pages | `app/web/routes.py`, `static/translate.html`, `templates/index.html` | `GET /`: sentence page, calls `POST /api/translate` only; `GET /lookup` + `POST /translate`: single-word SQL lookup, bypasses the router |
| Router | `app/controller/router.py` | `route(TranslationRequest) -> TranslationResult` |
| English parser | `app/controller/english_parser.py` | Should use `app/nlp/lemmatizer.LemmaNormalizer` |
| Foreign parser | `app/controller/foreign_parser.py` | LLM-based; uses `grammar_service.get_morphology_info` |
| Dictionary | `app/services/dictionary_service.py` | SQL over `lexeme` / `sense` / `v_gloss_candidates` |
| Vector search | `app/services/vector_service.py` | pgvector over `sense_embedding` |
| Grammar | `app/services/grammar_service.py` | SQL at call time, see §5 |
| Fallback | `app/controller/fallback.py` | A word miss becomes an `OOVWord` (listed in `unknown_words`); LLM failures become a flagged `TranslationResult`. Never silent |
| Translator | `app/controller/translator.py` | `build_prompt(mode="rag")` + `LLMClient`; parses the JSON reply, one retry |

How a dictionary miss cascades (exact match, then looser matches, then
vector search, then fallback) is not settled yet.

## 4. Data model (Postgres 16 + pgvector)

One database holds the lexicon, the grammar and the vectors. Everything a
language owns hangs off `lang.lang_id`. Schema files are idempotent
(`IF NOT EXISTS`).

```text
lang ─┬─< lexeme ─< sense ─< sense_embedding   (vector(768), HNSW cosine)
      │     │  └─< derivation ─< derivation_part
      │     └── pos (lookup, seeded by init_db.py)
      └─< grammar_rule   (kind, rule_key, concept_tags TEXT[], doc JSONB)

view v_gloss_candidates = sense ⋈ lexeme ⋈ lang   (English → target candidates)
```

| Table | Holds | Yopowi count |
| --- | --- | --- |
| `lexeme` | One dictionary entry: spelling, IPA, POS, raw English gloss, `source` = `vulgar` or `supplement` | 3,015 |
| `sense` | One English meaning per row, with `gloss_norm` lookup key | 4,402 |
| `derivation`, `derivation_part` | How derived words are built (`lawyer = law-DOER`) | 353 recipes |
| `grammar_rule` | One JSONB document per rule; `kind` is typology, orthography, affix, particle, pronoun_set, possessive_set or collision | 68 |
| `sense_embedding` | One vector per **sense**, not per lexeme; Nomic Embed v1.5, 768 dims | — |

The `db/analytics_schema.sql` file adds an optional star schema for evaluation
logging: `fact_translation` plus `dim_model`, `dim_prompt` and `dim_date`.
The `lang` table doubles as the language dimension.

Run `python db/init_db.py` to apply both files and seed `pos`. It runs in one
transaction. It drops the obsolete pre-Sprint-2 tables and asks before
re-creating any existing tables. Pass `--yes` for non-interactive use.

The pydantic models in `app/models/schemas.py` (`DictionaryEntry`,
`GrammarRule`, `ParsedSegment`, `TranslationRequest`, `TranslationResult`) are
the shapes passed between layers. `DictionaryEntry` mirrors a
`v_gloss_candidates` row (one sense of a word), and `GrammarRule` mirrors a
`grammar_rule` row. Both use `lang` (the `lang.code`, e.g. `"yopowi"`), never
`language`.

## 5. Grammar access

- Grammar handling is **LLM-only**: the rules go into the prompt. There is no rule-based grammar engine.
- Each `grammar_service` function runs its SQL when called, for one `lang` code. There is **no in-memory registry or startup cache**. If caching is ever needed, it goes inside these functions.
- An unknown `lang` raises `ValueError`. It never returns an empty list silently.

| Function | Used by | Query |
| --- | --- | --- |
| `get_grammar_rules(tags, lang)` | Translator | `concept_tags @> tags` (GIN) |
| `get_rules_by_kind(kind, lang)` | Translator | Typology and orthography go in every prompt |
| `get_all_rules(lang)` | Full-context baseline | All 68 Yopowi rules |
| `get_morphology_info(ipa, lang)` | Foreign parser | Allomorph match on `doc` (GIN `jsonb_path_ops`) plus any `COLLISION.<ipa>` rule |

## 6. LLM backend abstraction

- `app/llm/base.py` defines `LLMClient.generate(messages) -> LLMReply` (final answer, model name, tokens in/out) and `LLMError`. Callers depend only on this interface. Embeddings are separate (`app/ingestion/embedder.py`).
- `app/llm/client.py` `get_llm_client()` returns one OpenAI-compatible client (`langchain_openai.ChatOpenAI`) for every provider. Providers differ only in their default base URL and whether a key is needed.
- Reasoning markup (gpt-oss channels, Qwen 3 `<think>`) is stripped from the answer.
- Switching backends is a `.env` change, not a code change. No model name is hard-coded.

| Provider | Default `LLM_BASE_URL` | Key (`LLM_API_KEY`) |
| --- | --- | --- |
| `lmstudio` | `http://localhost:1234/v1` | optional |
| `ollama` | `http://localhost:11434/v1` | none |
| `openai` | `https://api.openai.com/v1` | required |

`LLM_MODEL` is required for all three; `LLM_TIMEOUT_SECONDS` defaults to 120.

`app/llm/lmstudio_cli.py` is a standalone tool for checking the LM Studio
connection and chatting with the model (`python -m app.llm.lmstudio_cli --check`).
It talks to the server with `requests` and does not go through `LLMClient`.

## 7. Ingestion (build time, offline)

```text
data/conlang/ ─┬─ parse_dictionary.py ──► lexeme, sense, derivation*
               ├─ parse_grammar.py    ──► grammar_rule
               └─ embed_and_index.py  ──► sense_embedding
                  (orchestrated by app/ingestion/run_ingestion.py; stubbed)

data/conlang/YopowiDictionary.csv ── load_dictionary.py ──► lang, lexeme, sense   (working)
```

- **Source files** are in `data/conlang/`: `YopowiDictionary.csv`, `Yopowi.vulgar`, `YopowiGrammar.html`, `YopowiFull.html`, `YopowiSupplement.csv`, plus a supplemental vocab reference.
- **Requirements:** ingestion must be idempotent (dedupe on `source_row_hash` and `source_hash`) and language-agnostic (every function takes a `lang`).
- **Input:** ingestion reads from `data/conlang/`. The `data/raw/` and `data/processed/` folders are empty placeholders.

**Spark is deprecated for now.** The earlier Bronze/Silver/Gold Parquet output
was removed from the repo and is planned for a later sprint. Don't add Spark
code, dependencies or Bronze/Silver/Gold folders unless a task asks for it.

## 8. Evaluation

The evaluation method is **round-trip**: translate a reference sentence
forward and back, then fuzzy-match the result against the original.

| Metric | File | Measures |
| --- | --- | --- |
| E1 | `evaluation/retrieval_toggle.py` | Quality with retrieval on vs. off (RAG vs. baseline) |
| E2 | `evaluation/held_out_accuracy.py` | Accuracy on held-out dictionary words |
| E3 | `evaluation/round_trip.py` | Round-trip similarity to the original |

- **Gold set:** `evaluation/test_sentences/gold_standard.json` is still an empty placeholder.
- **Saved results:** `evaluation/results/*.json` are runs from earlier prototype work (full-context vs. RAG, several models and context sizes, embedding-threshold sweeps). They are references, not output from code in this repo.

## 9. Deployment and configuration

| Path | Purpose |
| --- | --- |
| `docker-compose.yml` | Two services: `postgres` (`pgvector/pgvector:pg16`, port 5432) and `python-app` (port 8000). On a new volume Postgres loads `db/raej_demo_seed.sql`. No LLM settings |
| `db/raej_demo_seed.sql` | `pg_dump` of schema + Yopowi dictionary (`lang`, `pos`, `lexeme`, `sense`), made with `load_dictionary.py`; regenerate steps are in its header |
| `app/Dockerfile` | Python 3.14 slim image that runs `uvicorn app.main:app` |
| `.dockerignore` | Keeps `.env`, `.venv`, `data/` and `evaluation/results/` out of the image |
| `setup.sh` | Sprint 2 demo: checks Docker, creates `.env`, starts the stack, loads the seed into an empty DB, checks `/health`, `/health/db` and one lookup, prints URLs |
| `setup_sh.bak` | Previous EC2/venv bootstrap script, kept for reference (deprecated) |
| `.env.example` | Lists every env var; copy it to `.env` (git-ignored). The demo needs only `POSTGRES_*`; the LLM variables are commented out as deprecated |

No LLM runs in, or is configured for, the Sprint 2 stack. When one is
added, it stays external to Compose, and the container must point at the
LLM host, not at `localhost`.

## 10. Commands

```bash
pip install -r requirements.txt
python -m spacy download en_core_web_sm   # needed by app/nlp and its tests
./setup.sh                                # the whole demo stack, checked end to end
docker compose down                       # stop (-v also deletes the database)

# Developing against the host instead:
cp .env.example .env
docker compose up -d postgres             # new volume loads db/raej_demo_seed.sql
uvicorn app.main:app --reload             # /, /translate, /health and /health/db
python -m app.ingestion.load_dictionary   # reload the dictionary from CSV (idempotent)
pytest                                    # DB tests need RAEJ_TEST_DSN;
                                          # live LM Studio test needs RAEJ_LIVE_LMSTUDIO=1
```

## 11. Directory map

```text
app/
  main.py          FastAPI app, /health and /health/db
  db.py            Postgres connection helper
  web/             form routes + Jinja2 template
  controller/      router, english/foreign parsers, translator, fallback
  services/        dictionary, vector, grammar query interfaces
  nlp/             spaCy lemmatizer
  llm/             LLMClient interface, provider adapters, LM Studio CLI
  ingestion/       parse + embed + index pipeline
  models/          shared pydantic schemas
db/                schema SQL + init_db.py
data/conlang/      source dictionary and grammar files
evaluation/        E1/E2/E3 scripts, gold set, saved results
tests/             one test file per area
build_gold.py      draft gold-set builder
project_docs/, Claude outputs/   course reports, ERD, ingestion spec, Jira export (reference only)
LangChain_Example/ standalone RAG example (not imported by app)
```
