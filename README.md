# RAEJ

A bidirectional, retrieval-augmented machine translation system for
low-resource and constructed languages, built as a team project for
ITCS 5160. RAEJ translates between English and a target language
(a constructed language, or Cherokee) in either direction, explicit
direction and language selection is made by the user in the UI —
there is no language auto-detection.

## Architecture

- A **direction router** sends input text to one of two parsers based on
  the user's selected source language: a rule-based **English parser**
  (spaCy) or an LLM-based **foreign-language parser** (used because no
  trained NLP model exists for the target language).
- A **Grammar store** (Postgres `grammar_rule` table, JSONB documents)
  holds morphology info and grammar rules. It is loaded into an in-memory
  grammar registry at app startup and queried separately by the
  foreign-language parser and the main translator.
- A **Vector DB** (Postgres + pgvector, via LangChain's `PGVector` store
  from `langchain-postgres`) stores embeddings of dictionary glosses for
  semantic matching between English terms and target-language words.
- A **Dictionary DB** (Postgres) stores dictionary entries (word, gloss,
  part of speech, romanization), linked to the Vector DB by dictionary ID.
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
  dictionary and grammar materials, generates embeddings, and populates
  the relational, JSONB, and vector tables in Postgres. It is idempotent and language-agnostic.
- An **evaluation harness** (`evaluation/`) scores retrieval on/off
  comparison (E1), held-out dictionary word accuracy (E2), and round-trip
  consistency (E3).

## Setup

1. `pip install -r requirements.txt`
2. `python -m spacy download en_core_web_sm`
3. `cp .env.example .env` and fill in your DB connection strings and
   chosen `LLM_PROVIDER` settings.
4. For the Postgres + app stack: `cp .env.example .env`
   (edit passwords), then `docker compose up -d`. See `setup.sh` for
   one-time EC2 host setup.
5. Run the app: `uvicorn app.main:app --reload` (or `docker compose up`).

## Web framework

This project uses **FastAPI** (+ Uvicorn) for the web layer.

## Status

Scaffolding only — see TODOs throughout `app/`, `evaluation/`, and `db/`
for unimplemented pieces.
