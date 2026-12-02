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

- **Full-context baseline:** every grammar rule and the whole dictionary go in the prompt.
- **RAG:** only the retrieved dictionary words and the relevant grammar rules go in the prompt.

The app runs RAG by default. Full-context mode (SCRUM-127) is available as
`mode: "full"` on `POST /api/translate` and as the page's context toggle; it
needs a model loaded with at least 40,960 tokens of context (§6).

The user picks the source and target language with a toggle. On the
translate page, the toggle is set automatically from the letters of the
input (English or Yopowi); the user can still change it before translating.
This uses the Spark ML word-language classifier (SCRUM-134 experiment, §7).

## 2. Implementation status

| Area | Path | Status |
| --- | --- | --- |
| Postgres schema | `db/postgres_schema.sql`, `db/analytics_schema.sql` | **Done** |
| Schema init script | `db/init_db.py` | **Done**, tested |
| Database build/update | `db/load_db.sh` | **Done**, tested: schema, dictionary + grammar, conventions, embeddings; only what is missing (§9) |
| LLM client | `app/llm/base.py`, `client.py` | **Done**: one OpenAI-compatible client for LM Studio, Ollama and OpenAI |
| LM Studio connection CLI | `app/llm/lmstudio_cli.py` | **Done**, tested |
| English lemmatizer (spaCy) | `app/nlp/lemmatizer.py` | **Done**, tested |
| Dictionary service | `app/services/dictionary_service.py` | **Done**: `search_by_word`, `lookup_by_gloss`, `lookup_by_spelling`, `get_all_lexemes`, `get_lexemes_by_ids`, `get_derivation`, `get_languages`, `get_lang_name` |
| Grammar service | `app/services/grammar_service.py` | **Done**: SQL on every call, see §5 |
| Vector service | `app/services/vector_service.py` | **Done**: `semantic_search` (exact gloss match first, then pgvector over `sense_embedding`, cutoff `SIMILARITY_THRESHOLD`) |
| Analytics logging | `app/services/analytics_service.py` | **Done**: one `fact_translation` row per translation |
| Prompt builder | `app/prompting/builder.py`, `render.py`, `few_shot_v2.json` | **Done**: prompt v1 (zero-shot) and v2 (few-shot); `mode="rag"` or `"full"`; grammar as text or JSON (`PROMPT_GRAMMAR_FORMAT`) |
| Controller | `app/controller/` | **Done**: router, English parser, Yopowi parser, translator, fallback (§3) |
| Grammar rule selection | `app/controller/grammar_concepts.py` | **Done**, tested (SCRUM-86); the router calls `select_rules` for English → Yopowi (SCRUM-136); `evaluation/selected_rules.py` lists its picks per test sentence |
| JSON API | `app/api/routes.py` | **Done**: `POST /api/translate`, `GET /api/languages`; `POST /api/detect-language` (SCRUM-134 experiment); `GET /api/gold-sentences` (SCRUM-154) |
| Language detection | `app/services/language_detect.py`, `word_language_<lang>.json` | **Experiment** (SCRUM-134), tested: labels each word English or Yopowi with the weights exported by the Spark model; no Spark at runtime (§7) |
| Health checks | `app/main.py`, `app/db.py` | **Done**, tested: `/health` (Postgres, LLM reachable, active provider and model), `/health/db` (runs `SELECT version()`, 503 if Postgres is down) |
| Web UI | `app/web/` | **Done**: `/` sentence page (calls `POST /api/translate`; sets the direction toggle from `POST /api/detect-language`); `/lookup` is the Sprint 2 single-word SQL demo (no LLM) |
| Ingestion | `app/ingestion/` | **Done**: dictionary, supplement, derivations and grammar (`run_ingestion.py`), conventions, embeddings (§7) |
| Evaluation | `evaluation/` | **Done**: `run_eval.py` and its reports (§8). E1 `retrieval_toggle.py` and E3 `round_trip.py` are still stubs |
| Spark pipeline | `app/pipeline/` | **Done**, tested (`pytest -m spark`): Bronze, Silver, Gold, Spark SQL, Spark ML model (§7) |
| Gold-set draft builder | `build_gold.py` | Standalone script (plain Python, reads `YopowiDictionary.csv`) |

"Stub" means the signature and docstring are in place and the body raises
`NotImplementedError`. The docstrings are the contract.

**Not finished yet:**

- **Full-context vs. RAG comparison (SCRUM-127).** Full mode runs through the
  router, the API, the page and `run_eval --modes full,rag`; the final
  comparison run and its write-up are still to come.
- **Yopowi → English is preliminary until SCRUM-112.** Words are matched by
  whole spelling, with a crude stem finder (SCRUM-131); the LLM works out the
  affixes from the grammar rules. Prompt v1 only.

## 3. Runtime request flow

```text
Web UI (/)  or any client
   │  POST /api/translate  {text, direction, lang}
   ▼
Router  (app/controller/router.py)     plain if/else on direction, no LLM
   │
   ├── en_to_target ──► English parser (spaCy lemma + POS)
   │                       │  per distinct lemma, up to 3 words each:
   │                       │    noun/verb/adj/adv: exact gloss ──miss──► vector search ──miss──► unknown word
   │                       │    pronoun/preposition/conjunction/possessive det: exact gloss only
   │                       │    auxiliaries, articles, everything else: no lookup
   │                       ▼
   │                    grammar: select_rules: TYPOLOGY, ORTHOGRAPHY, derivations + rules matching the sentence's concepts (SCRUM-136)
   │
   └── target_to_en ──► Yopowi parser (whole words, preliminary)
                           │  two-word spelling ──► whole spelling ──miss──► stem candidates ──miss──► unknown word
                           ▼
                        grammar: every rule, collision notes included
   │
   ▼
Translator (LLM)   RAG prompt from the words + rules; JSON reply, one retry
   │
   ▼
analytics_service: one fact_translation row
   │
   ▼
TranslationResult  (translation, unknown_words, or a fallback with fallback_code)
```

| Step | Module | Notes |
| --- | --- | --- |
| Web pages | `app/web/routes.py`, `static/translate.html`, `templates/index.html` | `GET /`: sentence page, calls `POST /api/translate`, and `POST /api/detect-language` while the user types to set the direction toggle; `GET /lookup` + `POST /translate`: single-word SQL lookup, bypasses the router |
| API | `app/api/routes.py` | `POST /api/translate` (422 bad input, 503 a server is down, 500 misconfiguration), `GET /api/languages`. Optional `mode`: `rag` (default) or `full` (SCRUM-127). `POST /api/detect-language` `{text, lang}` → `language`, average `p_english`, a label per word (503 if the weights file is missing). The translate response also carries `lookups` (how each English word was found), `rules` (each rule given to the model, as text, with its source) and `gold` (the matching gold-set sentence, or null) (SCRUM-137). `GET /api/gold-sentences` → `[{id, en, yo}]` in file order, `[]` if `data/gold_set.json` is missing; the page's *Try a gold sentence* list (SCRUM-154) |
| Router | `app/controller/router.py` | `route(TranslationRequest) -> TranslationResult`; `retrieve` (English) and `retrieve_foreign` (Yopowi) |
| English parser | `app/controller/english_parser.py` | `app/nlp/lemmatizer.LemmaNormalizer` |
| Yopowi parser | `app/controller/foreign_parser.py` | Splits into words, strips punctuation, lower-cases. No DB, no LLM. Unmatched words get crude stem candidates from `router.stem_candidates` (hyphen split + affix strip, §2); a real affix parser comes in SCRUM-112 |
| Dictionary | `app/services/dictionary_service.py` | SQL over `lexeme` / `sense` / `v_gloss_candidates` |
| Vector search | `app/services/vector_service.py` | pgvector over `sense_embedding`; the router calls it with `fill_with_vectors=False` (exact matches are not topped up with vector hits) |
| Grammar | `app/services/grammar_service.py` | SQL at call time, see §5 |
| Fallback | `app/controller/fallback.py` | A word miss becomes an `OOVWord` (listed in `unknown_words`); a request that can't be translated becomes a flagged `TranslationResult` with a `fallback_code` (`llm_unavailable`, `llm_bad_reply`, `retrieval_unavailable`, `config_error`, `unsupported_direction`). Never silent |
| Translator | `app/controller/translator.py` | `build_prompt(mode="rag")`, or `mode="full"` (whole dictionary and grammar, no retrieval; `words` left empty) + `LLMClient`; parses the JSON reply, one retry |
| Logging | `app/services/analytics_service.py` | `log_translation`: dimension rows upserted, then one `fact_translation` row; `retrieval_enabled` is FALSE for full mode (both modes share the template, so this column tells them apart) |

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
| `lexeme` | One dictionary entry: spelling, IPA, POS, raw English gloss, `source` = `vulgar` or `supplement` | 3,037 |
| `sense` | One English meaning per row, with `gloss_norm` lookup key | 4,424 |
| `derivation`, `derivation_part` | How derived words are built (`lawyer = law-DOER`) | 347 recipes |
| `grammar_rule` | One JSONB document per rule; `kind` is typology, orthography, affix, particle, pronoun_set, possessive_set, collision or convention | 68 from the grammar + 4 team conventions |
| `sense_embedding` | One vector per **sense** and embedding model, not per lexeme; Nomic Embed v1.5, 768 dims | one per sense, per model |

Counts are from `db/raej_demo_seed.sql`. The 4 conventions come from
`data/conlang/yopowi_conventions.json` and are added by `db/load_db.sh`;
the seed doesn't have them.

The `db/analytics_schema.sql` file adds a star schema for evaluation
logging: `fact_translation` plus `dim_model`, `dim_prompt` and `dim_date`.
The `lang` table doubles as the language dimension. Every translation the
router makes writes one `fact_translation` row.

`python db/init_db.py` applies both files and seeds `pos`. It runs in one
transaction. It drops the obsolete pre-Sprint-2 tables and asks before
re-creating any existing tables. Pass `--yes` for non-interactive use.
`db/load_db.sh` runs it for you (§9).

The pydantic models in `app/models/schemas.py` (`DictionaryEntry`, `Lexeme`,
`GrammarRule`, `ParsedSegment`, `TranslationRequest`, `TranslationResult`,
and others) are the shapes passed between layers. `DictionaryEntry` mirrors a
`v_gloss_candidates` row (one sense of a word), and `GrammarRule` mirrors a
`grammar_rule` row. Both use `lang` (the `lang.code`, e.g. `"yopowi"`), never
`language`.

## 5. Grammar access

- Grammar handling is **LLM-only**: the rules go into the prompt. There is no rule-based grammar engine.
- Each `grammar_service` function runs its SQL when called, for one `lang` code. There is **no in-memory registry or startup cache** (one process-wide connection pool only). If caching is ever needed, it goes inside these functions.
- An unknown `lang` raises `ValueError`. It never returns an empty list silently.

| Function | Used by | Query |
| --- | --- | --- |
| `get_rules_except_kind(kind, lang)` | Not used by the router since SCRUM-136 (English → Yopowi uses `grammar_concepts.select_rules`) | Every rule except kind `collision` |
| `get_all_rules(lang)` | Router, Yopowi → English; full-context render; `run_eval`, `order_check` | All rules of the language |
| `get_rules_by_kind(kind, lang)` | Prompt builder (ORTHOGRAPHY spelling table); `grammar_concepts` | One kind |
| `get_grammar_rules(tags, lang)` | `grammar_concepts` | `concept_tags @> tags` (GIN) |
| `get_morphology_info(ipa, lang)` | Nothing yet (for the SCRUM-112 parser) | Allomorph match on `doc` (GIN `jsonb_path_ops`) plus any `COLLISION.<ipa>` rule |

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

`LLM_MODEL` is required for all three; `LLM_TIMEOUT_SECONDS` defaults to 120;
`LLM_TEMPERATURE` is optional.

`app/llm/lmstudio_cli.py` is a standalone tool for checking the LM Studio
connection and chatting with the model (`python -m app.llm.lmstudio_cli --check`).
It talks to the server with `requests` and does not go through `LLMClient`.

## 7. Ingestion (build time, offline)

```text
data/conlang/YopowiDictionary.csv ─┐
data/conlang/Yopowi.vulgar ────────┼─ run_ingestion.py ──► lang, lexeme, sense,
data/conlang/YopowiSupplement.csv ─┘   (parse_dictionary,      derivation, derivation_part,
                                        parse_grammar, load)   grammar_rule
data/conlang/yopowi_conventions.json ── load_conventions.py ──► grammar_rule (kind 'convention')
sense rows ── run_embeddings.py (embed_and_index, embedder) ──► sense_embedding
```

`db/load_db.sh` runs all three steps, in this order, only when needed.

| Module | Role |
| --- | --- |
| `run_ingestion.py` | Dictionary, supplement, derivations and grammar for one language |
| `load_conventions.py` | Team grammar conventions (SCRUM-122). Re-running the ingestion doesn't remove them |
| `run_embeddings.py`, `embed_and_index.py`, `embedder.py` | Nomic embeddings for every sense without a vector for the configured model (`EMBED_PROVIDER` / `EMBED_MODEL`) |
| `check_embeddings.py` | Checks stored vector counts and a live vector search |
| `build_baseline_context.py` | Writes the full-context prompt context to a file (e.g. `data/gold/yopowi/baseline_context.txt`) and reports its size |
| `load_dictionary.py` | The older Sprint 2 loader: dictionary CSV → `lang`, `lexeme`, `sense` only. Superseded by `run_ingestion.py` |

- **Requirements:** ingestion is idempotent (dedupe on `source_row_hash` and `source_hash`) and language-agnostic (every function takes a `lang`).
- **Input:** ingestion reads from `data/conlang/`. The `data/raw/` and `data/processed/` folders are empty placeholders.

**Spark (Sprint 4):** a PySpark Bronze/Silver/Gold pipeline plus one Spark ML
model in `app/pipeline/`: SCRUM-107 (setup, Bronze, runner), SCRUM-109
(Silver), SCRUM-110 (Gold + Spark SQL) and SCRUM-134 (model).

```text
data/conlang/ ── bronze.py ──► bronze/<lang>/  dictionary, supplement, vulgar_lines, conventions
              ── silver.py ──► silver/<lang>/  lexeme, sense, derivation, derivation_part, grammar_rule
              ── gold.py ────► gold/<lang>/    pos_features, lexicon_stats (summaries, Spark SQL),
                                               word_language (model input: word, label)
gold/word_language ── model.py ──► evaluation/results/sprint4/model_results.md, model_metrics.json
                               └─► app/services/word_language_<lang>.json (weights for the app)
```

- **Model (SCRUM-134 experiment):** predicts whether a single word is Yopowi
  or English from its letters. `word_language` holds the dictionary spellings
  (label `yopowi`) and the words of the English glosses (label `english`);
  words in both lists are dropped. Features are character 2- and 3-grams of
  `^word$`; multinomial logistic regression; 80/20 split, seed 42. Accuracy
  0.978 against a 0.548 majority baseline. It has no outside English data:
  "English" means "spelled like the dictionary's glosses". It replaced a
  part-of-speech classifier that scored below its majority baseline.
- **Weights for the app:** the model layer exports the n-gram vocabulary,
  weights and intercepts to `app/services/word_language_<lang>.json`
  (committed, about 255 KB; every model run rewrites it).
  `language_detect.py` scores words with them in plain Python, so the app
  needs no Spark; a test checks it matches Spark's probabilities. A sentence
  is labelled by the average P(english) of its words, which hasn't been
  evaluated (the model was tested on single words only).
- It runs in its own Docker service, `spark` (Compose profile `pipeline`):
  Java 11 (Temurin) and Spark 3.5.0, matching the course HDFS playground,
  with Python 3.11. It runs `local[*]` by default; `SPARK_MASTER`,
  `SPARK_INPUT_ROOT` and `SPARK_OUTPUT_ROOT` in `.env` override that
  (only local mode is tested).
- It writes Parquet under `data/spark/bronze|silver|gold/` (git-ignored; not
  `data/gold/`) and results under `evaluation/results/sprint4/`.
- It doesn't replace `run_ingestion.py` as the Postgres loader, and doesn't
  write to Postgres.

## 8. Evaluation

The planned method is **round-trip**: translate a reference sentence forward
and back, then fuzzy-match the result against the original. Round trip needs
Yopowi → English (SCRUM-112), so for now `run_eval` scores the English →
Yopowi output against the gold Yopowi sentence.

- **Gold set:** `data/gold_set.json`. 25 sentences (gs-001..gs-025), the test set.
  The 75 drafted sentences are in `gold_sentences_test_set_pre_review.json`
  (repo root); sentences 26–75 are the only source of prompt examples
  (`few_shot_v2.json` uses gs-057, gs-059, gs-063).
- **OOV probes:** `evaluation/test_sentences/oov_probes.json`.

| File | Does |
| --- | --- |
| `evaluation/run_eval.py` | RAG on the gold set, per prompt version and model (SCRUM-113); with `--modes full,rag` also the full-context baseline, plus a side-by-side table with full ÷ RAG ratios (SCRUM-127). Every sentence goes through `router.route()`; writes `<tag>.md`, `.csv`, `.json` and charts to `evaluation/results/`. `--prompt-cache on\|off\|unknown` is recorded, not controlled. A prompt the server read less than 75% of is flagged as cut off |
| `evaluation/metrics.py` | The metric functions `run_eval` uses (no DB, no LLM) |
| `evaluation/detail_report.py` | Per-sentence report for a `run_eval` results file (SCRUM-114) |
| `evaluation/order_check.py` | Possessive and future word-order checks on results files |
| `evaluation/selected_rules.py` | Which rules `grammar_concepts.select_rules` picks per test sentence |
| `evaluation/calibrate_threshold.py` | Calibrates `SIMILARITY_THRESHOLD` for the configured embedding model (SCRUM-126) |
| `evaluation/held_out_accuracy.py` | E2: one prompt-v1 `run_eval` run on the gold set |
| `evaluation/retrieval_toggle.py` | E1 retrieval on vs. off (RAG vs. baseline): **stub** |
| `evaluation/round_trip.py` | E3 round trip: **stub** (needs SCRUM-112) |

**Saved results:** `evaluation/results/` holds `run_eval` output (e.g.
`final.json`, `final_ollama.json`), threshold calibrations, and older runs
from prototype work that weren't made by code in this repo.

## 9. Deployment and configuration

| Path | Purpose |
| --- | --- |
| `docker-compose.yml` | Two services: `postgres` (`pgvector/pgvector:pg16`, port 5432) and `python-app` (port 8000, reads `.env`). The LLM and the embedding server run **outside** the stack (by default Ollama on the host). Inside the container, `LLM_BASE_URL` / `EMBED_BASE_URL` are replaced by `DOCKER_LLM_BASE_URL` / `DOCKER_EMBED_BASE_URL` (default `http://host.docker.internal:11434/v1`). On a new volume Postgres loads `db/raej_demo_seed.sql` |
| `db/load_db.sh` | **The way to build or update a database**, Docker or your own Postgres. Checks what is missing and does only that: schema, dictionary + grammar, conventions, embeddings. `--check` reports without changing anything; `--embed` / `--no-embed`; `--rebuild` drops and re-creates the RAEJ tables. Reads `POSTGRES_*` and `EMBED_*` from `.env` |
| `db/raej_demo_seed.sql` | Older `pg_dump` (schema, dictionary, supplement, derivations, grammar; no embeddings). It does **not** have the team conventions; run `db/load_db.sh` after it to add them and the embeddings |
| `app/Dockerfile` | Python 3.14 slim image; installs the spaCy English model (`en_core_web_sm`) and runs `uvicorn app.main:app` |
| `.dockerignore` | Keeps `.env`, `.venv`, `data/` and `evaluation/results/` out of the image |
| `setup.sh` | Starts the stack, loads the seed if needed and checks `/health` (no LLM, conventions or vectors: run `db/load_db.sh` after it). The full setup is README.md section 6.3 |
| `setup_sh.bak` | Previous EC2/venv bootstrap script, kept for reference (deprecated) |
| `.env.example` | Lists every env var; copy it to `.env` (git-ignored): `POSTGRES_*`, `LLM_*`, `EMBED_*`, `SIMILARITY_THRESHOLD`, `PROMPT_GRAMMAR_FORMAT` |

`SIMILARITY_THRESHOLD` depends on the embedding model: 0.69 for LM Studio's
`text-embedding-nomic-embed-text-v1.5`, 0.68 for Ollama's `nomic-embed-text`
(calibration files in `evaluation/results/`).

The full step-by-step setup (Ollama, `.env`, Docker or your own Postgres) is
in [README.md](README.md) section 6.3.

## 10. Commands

```bash
# Docker (see README.md section 6.3):
cp .env.example .env                      # then edit it
docker compose up -d --build              # postgres + python-app
db/load_db.sh                             # bring the database up to date (--check to preview)
docker compose down                       # stop (-v also deletes the database)

# Developing against the host instead:
pip install -r requirements.txt
python -m spacy download en_core_web_sm   # needed by app/nlp and its tests
uvicorn app.main:app --env-file .env --reload   # /, /lookup, /api/translate, /health
python -m evaluation.run_eval --prompts v1,v2 --runs 3
python -m evaluation.run_eval --modes full,rag --prompts v1 --runs 3   # SCRUM-127; full needs 40960 context
pytest                                    # DB tests need RAEJ_TEST_DSN;
                                          # live tests: RAEJ_LIVE_LMSTUDIO=1, RAEJ_LIVE_DB=1
```

## 11. Directory map

```text
app/
  main.py          FastAPI app, /health and /health/db
  db.py            Postgres connection helper
  api/             JSON API: /api/translate, /api/languages, /api/detect-language, /api/gold-sentences
  web/             sentence page (static/) + /lookup form (templates/)
  controller/      router, English/Yopowi parsers, grammar_concepts, translator, fallback
  services/        dictionary, vector, grammar queries; analytics logging;
                   language_detect + exported word_language_<lang>.json weights
  prompting/       prompt builder, shared renderers, few-shot examples
  nlp/             spaCy lemmatizer
  llm/             LLMClient interface, OpenAI-compatible client, LM Studio CLI
  ingestion/       parse + load + embed pipeline
  pipeline/        Spark Bronze/Silver/Gold, Spark SQL, Spark ML model (spark container)
  models/          shared pydantic schemas
db/                schema SQL, init_db.py, load_db.sh, demo seed
data/conlang/      source dictionary, grammar and conventions files
data/gold_set.json gold test set (25 sentences)
evaluation/        run_eval and report scripts, OOV probes, saved results
tests/             one test file per area
build_gold.py      draft gold-set builder
docs/, presentation/, project_docs/, Claude outputs/   diagrams, schema, sprint reports, poster, course sheets, ERD, ingestion spec, Jira export (reference only)
LangChain_Example/ standalone RAG example (not imported by app)
```
