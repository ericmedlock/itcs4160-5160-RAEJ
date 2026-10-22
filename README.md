# RAEJ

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
   machine, change them in `setup.sh` and/or `docker-compose.yml`.
3. Run `./setup.sh`. It starts everything, loads the data, checks
   every endpoint and prints the URLs.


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
   - <http://localhost:8000/> — web frontend: pick an English word and
     click Translate to see its Yopowi matches, looked up live in PostgreSQL
     (no LLM), plus service status
   - <http://localhost:8000/health> — backend liveness, returns `{"status": "ok"}`
   - <http://localhost:8000/health/db> — runs `SELECT version()` against
     PostgreSQL; returns 200 with a message naming the query, the query, and
     its result (the server version), or 503 if the DB is unreachable
4. Stop with `docker compose down` (add `-v` to also delete the database volume).

Tests: `pip install -r requirements.txt`, then `pytest`.

Services, ports, storage and configuration are documented in
[DEPLOYMENT.md](DEPLOYMENT.md).

## Architecture

- A **direction router** sends input text to one of two parsers based on
  the user's selected source language: a rule-based **English parser**
  (spaCy) or an LLM-based **foreign-language parser** (used because no
  trained NLP model exists for the target language).
- A **Grammar store** (Postgres `grammar_rule` table, JSONB documents)
  holds morphology info and grammar rules. It is queried with SQL at
  request time (no in-memory registry or startup cache), separately by the
  foreign-language parser and the main translator.
- A **Vector DB** (Postgres + pgvector, via LangChain's `PGVector` store
  from `langchain-postgres`) stores one embedding per dictionary sense
  (`sense_embedding`) for semantic matching between English terms and
  target-language words.
- A **Dictionary DB** (Postgres `lexeme` and `sense` tables) stores
  dictionary entries (spelling, IPA, part of speech, English glosses),
  linked to the Vector DB by `sense_id`.
- A **Main Translator** (LLM) assembles dictionary entries, grammar rules,
  a translation direction flag, and the source text into a translated
  sentence.
- All LLM calls go through a single client interface
  (`app/llm/client.py`) with one adapter per backend — LM Studio or the
  OpenAI API — selected at runtime via the `LLM_PROVIDER` env var.
  Each adapter wraps a **LangChain** chat model (`langchain-openai`; LM Studio
  exposes an OpenAI-compatible endpoint) rather than calling a provider SDK directly, and
  the Main Translator uses LangChain prompt templates to assemble the
  translation prompt.
- A build-time **ingestion pipeline** (`app/ingestion/`) parses source
  dictionary and grammar materials from `data/conlang/`, generates embeddings, and populates
  the relational, JSONB, and vector tables in Postgres. It is idempotent and language-agnostic.
- An **evaluation harness** (`evaluation/`) scores retrieval on/off
  comparison (E1), held-out dictionary word accuracy (E2), and round-trip
  consistency (E3).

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
