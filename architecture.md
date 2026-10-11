# RAEJ Architecture

This document describes the system that was scaffolded in this repository:
what each piece does, how data flows through it at runtime, and how the
supporting data stores get populated ahead of time. Code is scaffolding
only (interfaces, stubs, `NotImplementedError`) — this doc describes the
intended shape once implemented.

## Goals and constraints

- Bidirectional translation between **English** and a **target language**
  (a constructed language, or Cherokee), in either direction.
- The user explicitly selects source language, target language, and
  (implicitly) direction in the UI — **no language auto-detection**.
- No trained NLP model exists for the target language, so English and
  foreign-language parsing use fundamentally different strategies
  (rule-based vs. LLM-based).
- The LLM backend is not fixed — the team develops against LM Studio
  and the OpenAI API interchangeably, switched via config, not
  code changes.
- **LangChain** is the orchestration layer for LLM calls (chat model
  wrappers per backend), prompt assembly (prompt templates for the Main
  Translator), and retrieval (the Vector DB is accessed through
  LangChain's `PGVector` store), so the app isn't hand-rolling
  provider-specific request/response handling or prompt string
  concatenation.
- Ingestion (populating the data stores from source dictionary/grammar
  material) is a separate, idempotent, language-agnostic build-time step —
  no component should hard-code a specific language.

## Runtime request flow

```
                     ┌─────────────┐
                     │   Web UI    │  source text, source lang, target lang
                     └──────┬──────┘
                            │
                            ▼
                  ┌───────────────────┐
                  │  Direction Router │  plain conditional, no LLM
                  └─────────┬─────────┘
              source_lang = en │ source_lang = target
              ┌────────────────┴────────────────┐
              ▼                                  ▼
   ┌─────────────────────┐          ┌─────────────────────────┐
   │   English Parser     │          │   Foreign Language Parser│
   │  (rule-based, spaCy) │          │      (LLM-based)         │
   └──────────┬───────────┘          └─────────────┬─────────────┘
              │                                     │ morphology query
              │                                     ▼
              │                           ┌───────────────────┐
              │                           │    Grammar DB       │
              │                           │ (Postgres JSONB)     │
              │                           └──────────┬───────────┘
              │                                      │
              ▼                                      ▼
   ┌─────────────────────┐              ┌─────────────────────┐
   │     Vector DB         │◄────────────┤   Dictionary DB       │
   │ (Postgres/pgvector,   │  linked by   │    (Postgres)          │
   │  LangChain PGVector)  │  dict ID     │ word/gloss/POS/roman.  │
   └──────────┬────────────┘              └───────────┬────────────┘
              │ no match ──────────┐        no match ──┘
              │                    ▼
              │           ┌─────────────────┐
              │           │ Fallback Handler │
              │           └─────────────────┘
              ▼
   ┌─────────────────────────────────────────────┐
   │            Main Translator (LangChain LLM)     │
   │  inputs: dictionary entries, grammar rules,    │
   │  direction flag, source text                   │
   │  (prompt assembled via LangChain PromptTemplate)│
   └───────────────────────┬───────────────────────┘
                            │
                            ▼
                     ┌─────────────┐
                     │   Web UI    │  translated text
                     └─────────────┘
                            │
                  (round-trip mode: feed output
                   back through the pipeline in
                   reverse for consistency eval)
```

### Step by step

1. **Web UI** (`app/web/`) collects source text, source language, and
   target language via a plain HTML form (`templates/index.html`),
   submitted to `POST /translate` (`routes.py`).
2. **Direction Router** (`app/controller/router.py`) is a plain
   conditional — no LLM call — that dispatches based on the user's
   selected source language:
   - English source → **English Parser**
   - Foreign-language source → **Foreign Language Parser**
3. **English Parser** (`app/controller/english_parser.py`) uses spaCy to
   lemma-segment the source text, since a trained NLP model is available
   for English. Output feeds directly into the Vector DB / Dictionary DB
   lookups.
4. **Foreign Language Parser** (`app/controller/foreign_parser.py`) uses
   the LLM client (`app/llm/`) instead, since no trained NLP model exists
   for the target language. It first queries the **Grammar DB** for
   morphology info to help interpret the source text, then resolves
   identified terms against the **Dictionary DB**.
5. **Grammar DB** (`app/services/grammar_service.py`, Postgres JSONB
   `grammar_rule` table, loaded into an in-memory registry at startup)
   is queried two distinct ways against the same store:
   - morphology info, for the Foreign Language Parser
   - grammar rules, for the Main Translator
6. **Vector DB** (`app/services/vector_service.py`, Postgres + pgvector)
   stores embeddings of dictionary glosses and does semantic matching
   between English terms and target-language words.
7. **Dictionary DB** (`app/services/dictionary_service.py`, Postgres)
   stores dictionary entries — word, gloss, part of speech, romanization —
   linked to the Vector DB by dictionary ID.
8. **Fallback Handler** (`app/controller/fallback.py`): both the Vector DB
   and Dictionary DB have a "no match found" path. Rather than failing
   silently, a miss is routed here and surfaced as an explicit fallback
   result.
9. **Main Translator** (`app/controller/translator.py`, LLM) receives the
   retrieved dictionary entries, grammar rules, a direction flag, and the
   original source text, and generates the translated sentence.
10. Output returns to the **Web UI**. In **round-trip mode**, the
    translated output is fed back through the pipeline in reverse
    (target → English or vice versa) for consistency testing — this is
    what the evaluation harness's E3 metric measures.

## Build-time ingestion (offline, separate from runtime)

```
data/raw/  ──►  parse_dictionary.py  ──►  Dictionary DB (Postgres)
data/raw/  ──►  parse_grammar.py     ──►  Grammar DB (Postgres JSONB)
Dictionary DB  ──► embed_and_index.py ──► Vector DB (pgvector table
                                           sense_embedding, one vector per
                                           sense, Nomic Embed, 768 dims)
```

`app/ingestion/run_ingestion.py` orchestrates all three steps. The whole
pipeline is idempotent (safe to re-run against unchanged source material
without duplicating rows) and language-agnostic (every function takes a
`lang` parameter rather than hard-coding one). `db/postgres_schema.sql`
defines the Postgres tables: `lang`, `pos`, `lexeme` (one row per
dictionary entry; `source` = `vulgar` for the export or `supplement` for
team-added words), `sense` (one row per English meaning), `derivation` and
`derivation_part` (how derived words are built), `grammar_rule` (JSONB) and
`sense_embedding` (pgvector), plus the `v_gloss_candidates` view.
`db/init_db.py` applies that schema before ingestion runs.
`db/analytics_schema.sql` holds an optional star schema (`fact_translation`
with `dim_model`, `dim_prompt`, `dim_date`) for logging translations and
evaluation results; it is filled by the evaluation harness.

## LLM backend abstraction

The team is not committed to a single LLM provider and tests against
LM Studio (self-hosted, OpenAI-compatible endpoint) and the OpenAI API. To keep that swap out of application code:

- `app/llm/base.py` defines the common `LLMClient` interface
  (`generate()`, `embed()`).
- `app/llm/lmstudio_adapter.py` and `openai_adapter.py` each implement that interface for one backend, internally wrapping a
  **LangChain** chat model:
  - LM Studio → `langchain_openai.ChatOpenAI` pointed at `LMSTUDIO_BASE_URL`
    (LM Studio's local server is OpenAI-compatible, so no separate SDK is
    needed)
  - OpenAI → `langchain_openai.ChatOpenAI`
- `app/llm/client.py` is a factory: it reads `LLM_PROVIDER`
  (`lmstudio` | `openai`) from the environment and returns the
  matching adapter.
- Every caller — Foreign Language Parser, Main Translator, any future
  grammar-concept-identification step — depends only on `LLMClient`,
  never on a provider SDK or a `langchain_*` chat model class directly.
  Switching backends is a `.env` change, not a code change.
- Using LangChain's chat model wrappers (instead of each provider's raw
  SDK) means the adapters get a consistent message/response shape,
  streaming, and retry behavior for free, and the Main Translator can use
  LangChain's `PromptTemplate` to assemble the translation prompt from
  dictionary entries, grammar rules, the direction flag, and source text
  without hand-built string concatenation.

## Evaluation harness

`evaluation/` scores the system along three axes, using
`evaluation/test_sentences/gold_standard.json` as the held-out test set:

- **E1 — retrieval on/off** (`retrieval_toggle.py`): compares translation
  quality with the Vector DB/Dictionary DB retrieval path enabled vs.
  disabled, to quantify how much retrieval augmentation helps over the
  bare LLM.
- **E2 — held-out dictionary word accuracy** (`held_out_accuracy.py`):
  scores accuracy on dictionary words/sentences not used during
  ingestion, to measure generalization rather than rote lookup.
- **E3 — round-trip consistency** (`round_trip.py`): uses the UI's
  round-trip mode to translate a sentence and translate it back, scoring
  similarity against the original as a fidelity proxy.

## Data models

`app/models/schemas.py` defines the shared shapes passed between layers,
so the web, controller, services, and ingestion layers stay decoupled:

| Model               | Used for                                             |
|----------------------|-------------------------------------------------------|
| `DictionaryEntry`    | A row from the Dictionary DB (word, gloss, POS, romanization, language) |
| `GrammarRule`        | A document from the Grammar DB (concept tags, description) |
| `ParsedSegment`      | Output of English/Foreign parsers (text, lemma, POS) |
| `TranslationRequest` | UI-submitted request (source text, source/target lang, round-trip flag) |
| `TranslationResult`  | Final output, or a flagged fallback/error result     |

## Deployment

- `app/Dockerfile` builds the FastAPI app (build context is the repo
  root so it can see `requirements.txt`; entrypoint is
  `uvicorn app.main:app`).
- `docker-compose.yml` runs the full stack: Postgres (`pgvector/pgvector:pg16`
  + pgvector extension) and the `python-app` service built from `app/Dockerfile`.
- `setup.sh` does one-time Docker + Compose installation on a fresh EC2
  instance (Amazon Linux 2023 / Ubuntu).
- `.env.example` documents every environment variable needed: LLM
  provider selection, per-backend settings, and DB connection strings.
  Copy it to `.env` and fill in real values before running.

## Directory reference

```
app/
├── main.py              FastAPI entrypoint
├── Dockerfile            container build for the app service
├── web/                  UI layer: form routes + Jinja2 template
├── controller/            direction router, parsers, main translator, fallback
├── services/              query interfaces for Dictionary DB, Vector DB, Grammar DB
├── ingestion/              build-time parse/embed/index pipeline
├── models/                 shared pydantic schemas
└── llm/                    common LLM interface + per-backend adapters
evaluation/                 E1/E2/E3 scoring scripts + gold-standard test set
data/raw/, data/processed/  input and output of the ingestion pipeline
db/                          Postgres schema + init script
tests/                       unit test stubs, one file per app layer
```

## Status

Everything above is scaffolding: interfaces, function/class signatures,
and docstrings are in place, but bodies are `NotImplementedError` or
`pass  # TODO`. See the module docstrings throughout `app/`, `evaluation/`,
and `db/` for the contract each piece needs to fulfill.
