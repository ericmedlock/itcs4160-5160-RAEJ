# RAEJ

> **Sprint 3: to install, update or run the app, follow [README-SPRINT3.md](README-SPRINT3.md).**
> Once it's running, open <http://localhost:8000/> (the root URL on the default port, 8000)
> to launch the new web UI and translate a sentence in either direction.
> The "Run locally" quick start and `setup.sh` below are from Sprint 2: they load the
> dictionary only, with no LLM, grammar conventions or embeddings.

## Tested models

The chat model was tested **only with gpt-oss:20b**, with Nomic embeddings (`nomic-embed-text`).
Smaller models (for example llama3.2 3B) are untested and tend to drop or invent words, so
their results are not a fair test of the app. Setup: [README-SPRINT3.md](README-SPRINT3.md) §4.

Evaluation note: every LLM call now sends `LLM_SEED` (default 42) with the temperature. The
"consistency" figures (same output in every run) from evaluation runs after this change are not
comparable to the earlier ones (100% in the Sprint 3 baseline, 40% in the SCRUM-127 run).

Repeatable outputs: in LM Studio, load gpt-oss-20b with **parallel = 1** (`lms load openai/gpt-oss-20b
-c 40960 --parallel 1`). With parallel = 1, three runs of the 25 gold sentences gave identical outputs
in both directions, including the first call after a reload. With parallel > 1 (we had 4), outputs
differ from run to run even at temperature 0 with a seed (6 of 25 changed between identical prompts).
Ollama: the equivalent is `OLLAMA_NUM_PARALLEL=1` set before starting the server
(`OLLAMA_NUM_PARALLEL=1 ollama serve`). This is **untested**: we verified parallel = 1 only on LM Studio.

Official numbers (2026-11-22, parallel = 1 checked before and after the runs):
`evaluation/results/official_en.json` and `official_reverse.json`. They supersede `final2_*.json` and
`det_p1_*.json`, which ran before an unexplained LM Studio output shift on 2026-11-22.

## Team

- Ryan Brown
- Alec Pike
- Eric Medlock
- Justin Maccreery

## Repository

- **URL:** <https://github.com/ericmedlock/itcs4160-5160-RAEJ>
- **Visibility:** private. The instructor (`qcheng1-prog`) has collaborator access.
- **Default branch:** `main`. Each story is merged to `main` by pull request after one teammate reviews it.
- **Issue tracking:** Jira project RAEJ (story keys `SCRUM-<n>`).
- **Sprint 2 submission:** this repository's URL, with a `sprint2` branch holding the submitted snapshot.

## Project description

RAEJ is a bidirectional, retrieval-augmented machine translation system for
low-resource and constructed languages, built as a team project for
ITCS 4160/5160. It translates between English and a target language in
either direction, and the user picks the direction explicitly (there is no
language auto-detection). Instead of relying on what an LLM already knows,
RAEJ looks up the relevant dictionary entries and grammar rules for each
sentence in PostgreSQL (with pgvector for semantic matching) and gives only
that context to the LLM, so a small local model can translate a language it
has never seen.

## Run locally

Requirements: Docker Desktop (or Docker Engine + the Compose plugin) and
`curl`. No Python and no LLM are needed for the Sprint 2 demo.

*************  Quick start:  ******************************* 

1. `cp .env.example .env`
2. If ports 8000 (app) or 5432 (Postgres) are already in use on your
   machine, change the left-hand port in `docker-compose.yml` (e.g.
   `"5433:5432"`). For a new app port also change `APP_URL` in `setup.sh`;
   for a new Postgres port also set `POSTGRES_PORT` in `.env` (the host
   scripts, such as `db/load_db.sh`, connect through it).
3. Run `./setup.sh`. It starts everything, loads the data, checks
   every endpoint and prints the URLs.
4. For translation (an LLM, the settings and the rest of the data), follow
   [README-SPRINT3.md](README-SPRINT3.md) steps 4–8. Until then the app runs,
   but `/health` can report `"llm": true` with the `.env.example` placeholder
   model: it only checks that the LLM server answers.


By loading the inital URL ("localhost:8000/" by default) you can run a basic query against our DB and see a health check OK for the web frontend and the DB Backend (page is doing a SELECT version() against postgres on the default port ) you can see everything is running. 

****************** END of Quick Start ******************

You can also load everything by hand instead of using setup.sh by following the below instructions: 

1. `cp .env.example .env` and change the placeholder password if you like.
   `.env` is gitignored; never commit it.
2. `docker compose up --build`. The first time the database volume is
   created, Postgres loads `db/raej_demo_seed.sql` (schema + the Yopowi
   dictionary). To load it into a Postgres of your own instead:
   `psql -U <user> -d <db> -f db/raej_demo_seed.sql` (empty database,
   pgvector available).
3. Open:
   - <http://localhost:8000/> — sentence translation page: type an English
     sentence and see the Yopowi translation, the words (with glosses) and
     grammar rules used, unknown words and latency (needs an LLM; see
     "Translating" below)
   - <http://localhost:8000/lookup> — single-word lookup: pick an English word
     and see its Yopowi matches, looked up live in PostgreSQL (no LLM), plus
     service status
   - <http://localhost:8000/health> — always 200; reports each dependency:
     `{"status": "ok"|"degraded", "postgres": bool, "llm": bool, "llm_provider": ..., "model": ...}`
   - <http://localhost:8000/health/db> — runs `SELECT version()` against
     PostgreSQL; returns 200 with a message naming the query, the query, and
     its result (the server version), or 503 if the DB is unreachable
4. Stop with `docker compose down` (add `-v` to also delete the database volume).

Tests: `pip install -r requirements.txt`, then `pytest`.

Browser tests of the web UI (Playwright + Chromium, `tests/e2e/`): skipped by
plain `pytest`. With the app running and the model loaded:

```bash
pip install -r requirements-e2e.txt
python -m playwright install chromium
pytest -m e2e tests/e2e        # about 2 minutes; RAEJ_E2E_BASE_URL overrides http://localhost:8000
```

They fail on what must work (a translation and its panels appear, no error,
the direction guard, error messages, the same output three times in one
session) and only record the exact model text, which can drift after a model
reload. Results go to `evaluation/results/sprint5/ui_tests/`:
`ui_test_report.md`, screenshots (git-ignored), and `demo_backup.webm` / `.mp4`,
a 60-second happy-path recording kept as the showcase backup
(`pytest -m e2e tests/e2e/test_demo_video.py` re-records it).

### Translating (needs an LLM)

The English → Yopowi pipeline (`app.controller.router.route`) talks to any
OpenAI-compatible server. Set these in `.env` (see `.env.example`):

- `LLM_PROVIDER`: `lmstudio`, `ollama` or `openai`. `LLM_BASE_URL`
  defaults to the provider's local URL (or the OpenAI API).
- `LLM_MODEL`: the model id as the server lists it.
- `LLM_API_KEY`: needed for `openai`; optional for LM Studio and Ollama.
- `SIMILARITY_THRESHOLD`: 0.69 for LM Studio's Nomic embeddings
  (`text-embedding-nomic-embed-text-v1.5`), 0.68 for Ollama's
  (`nomic-embed-text`). Vector search also needs embeddings from the same provider:
  `EMBED_PROVIDER=ollama python -m app.ingestion.run_embeddings` (or
  `lmstudio`, the default).

**Context length:** load the model with at least **8192** tokens of
context. RAG prompts are about 2–3k tokens and reasoning models add 1–4k
output tokens. In LM Studio set it when loading the model. For Ollama, start
the server with `OLLAMA_CONTEXT_LENGTH=8192 ollama serve`, or use a Modelfile
with `PARAMETER num_ctx 8192`.

**Full-context mode** (SCRUM-127, `mode: "full"`) puts the whole dictionary and
grammar in every prompt, about 29,000 tokens, so load the model with at least
**40,960** tokens of context (`OLLAMA_CONTEXT_LENGTH=40960` for Ollama) and set
`LLM_TIMEOUT_SECONDS=300`. A smaller context silently cuts the prompt off.

Check the connection first: `python -m app.llm.lmstudio_cli --check` (for
Ollama add `--url http://localhost:11434/v1`).

**API.** `POST /api/translate` translates between English and a target language, in either direction;
`GET /api/languages` lists the languages; the interactive docs are at
<http://localhost:8000/docs>.

```bash
curl -s -X POST http://localhost:8000/api/translate \
  -H 'Content-Type: application/json' \
  -d '{"text": "My mother will buy a blue umbrella.", "direction": "en_to_target", "lang": "yopowi"}'
```

`text` is 1–500 characters; `direction` and `lang` are required; `mode` is optional:
`rag` (default) or `full`, the full-context baseline (see Context length). Both
directions work: `en_to_target`, and `target_to_en`, which is preliminary
(Yopowi words are matched by whole spelling). Responses: 200 with the translation (or
`is_fallback: true` and a `fallback_reason`), 422 for bad input, 503 when
the database, embedding server or LLM is unreachable, 500 when a setting
is missing.

Services, ports, storage and configuration are documented in
[DEPLOYMENT.md](DEPLOYMENT.md).

## Spark pipeline (Sprint 4)

A PySpark Bronze/Silver/Gold pipeline that runs in its own `spark` Docker
container (Java 11 Temurin, Spark 3.5.0, Python 3.11: the course HDFS
playground's Java and Spark versions). Docker is the only requirement. It
loads, cleans and aggregates the data, runs three Spark SQL queries and trains a
Spark ML model that labels words as English or Yopowi; the web page at `/` uses
that model live, as you type, to set the translation direction.

- **Run it (instructor guide):** [README-SPRINT4.md](README-SPRINT4.md)
- Team developer setup: [DEV-README-SPRINT4.md](DEV-README-SPRINT4.md)

## Architecture

![RAEJ architecture](docs/architecture_sprint4.png)

**Running today (Sprint 2).** Docker Compose starts two services on the
`app_net` network:

- `python-app` (FastAPI + Jinja2, port 8000): serves the web page and the
  API from one container (`/`, `/lookup`, `/translate`, `/api/...`, `/health`, `/health/db`).
- `postgres` (PostgreSQL 16 + pgvector, port 5432): all project data, in the
  `postgres_data` volume. It loads `db/raej_demo_seed.sql` the first time
  the volume is created.

**One database, three kinds of storage** (`db/postgres_schema.sql`), all
keyed by `lang_id`:

- **Relational lexicon:** `lang`, `pos`, `lexeme` (one row per dictionary
  word), `sense` (one row per English meaning), `derivation` and
  `derivation_part` (how derived words are built), plus the
  `v_gloss_candidates` view used for English → Yopowi lookup.
- **Grammar as JSONB documents:** `grammar_rule` (one rule per row, GIN
  indexes on `concept_tags` and `doc`). Replaces the MongoDB store from the
  proposal. Rules are fetched with SQL at request time; there is no
  in-memory registry or startup cache.
- **Vectors:** `sense_embedding`, one Nomic Embed v1.5 vector (768 dims) per
  English meaning, with an HNSW cosine index. Written directly with
  psycopg2 (we don't use LangChain's `PGVector` store, which keeps its own
  tables).
- **Analytics:** an optional star schema (`db/analytics_schema.sql`:
  `fact_translation` with `dim_model`, `dim_prompt`, `dim_date` and `lang`)
  for logging translation and evaluation runs.

**Ingestion** (`app/ingestion/`, run on demand, not a service) loads the
source files in `data/conlang/`. It is idempotent and language-agnostic. The
dictionary loader is on `main`; the derivation, grammar and embedding
loaders are implemented on the `ryan` branch, in testing, with the merge
expected early in Sprint 3.

**Translation pipeline (Sprint 3 target):**

- A **direction router** sends the text to a rule-based **English parser**
  (spaCy) or an LLM-based **foreign-language parser**, based on the
  user's selected source language (no auto-detection).
- English words are resolved through an **OOV fallback cascade** (exact
  match → POS-relaxed match → fuzzy trigram → vector similarity → build
  from affix rules → flag as `<word>`); see
  [docs/SearchPipelineAndFallbackStrategies.md](docs/SearchPipelineAndFallbackStrategies.md).
- The **main translator** (LLM, LangChain prompt templates) composes the
  sentence from the retrieved dictionary entries and grammar rules.
- **LLM access** goes through one client interface (`app/llm/client.py`),
  provider chosen in `.env`: LM Studio, Ollama or the OpenAI API, all over
  OpenAI-compatible HTTP (see "Translating" above).

**Evaluation** (`evaluation/`, Sprint 3) scores a validated gold-standard
sentence set by round-trip translation, and compares RAG with a full-context
baseline (the whole dictionary and grammar in every prompt).

## Web framework

This project uses **FastAPI** (+ Uvicorn) for the backend and Jinja2
templates for the frontend page.

## Status

Sprint 2: the stack starts with one command, the backend serves the
frontend page and health checks, and `/health/db` queries PostgreSQL.
Translation itself is still scaffolding; see TODOs throughout `app/`,
`evaluation/`, and `db/`.

See [ARCHITECTURE.md](ARCHITECTURE.md) for what is implemented and what is
still a stub.
