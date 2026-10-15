# RAEJ Architecture (as built)

This describes the working reference prototype on `finished_prototype`. It differs from the original scaffold in a
few places; each change and the reason for it is in `docs/prototype/BUILD_LOG.md`, and the summary table at the end
lists them.

## Goals and constraints

- Translate between **English** and a **constructed language** (Yopowi) in either direction, from a dictionary and a
  grammar only (no parallel corpus). The user picks the direction; there is no language detection.
- **Language-agnostic:** nothing names Yopowi in code. The language comes from config or CLI arguments (or, if only
  one is loaded, from the database), and every row hangs off `lang.lang_id`.
- **Runtime services:** Postgres 16 + pgvector (bundled container, or your own via `docker-compose.external-db.yml`),
  the Python app (FastAPI), and one LLM server: **LM Studio or Ollama** (both tested with `gpt-oss-20b` +
  `nomic-embed-text`), or optionally the OpenAI API (untested). MongoDB was removed.
- **LangChain** wraps the chat and embedding models (`langchain_openai.ChatOpenAI` / `OpenAIEmbeddings`, against the
  OpenAI-compatible endpoint of LM Studio or Ollama) and builds the prompt (`ChatPromptTemplate`). `LLM_PROVIDER` and
  `EMBEDDING_PROVIDER` pick the server; no code changes.

## Containers

```mermaid
flowchart LR
  LMS[LLM server: LM Studio :1234 or Ollama :11434<br/>gpt-oss-20b + nomic-embed-text<br/>this machine or another one]
  subgraph host[Your machine]
    subgraph compose[docker compose]
      PG[(postgres<br/>pgvector/pg16<br/>or your own)]
      ING[ingest<br/>one-shot]
      APP[app<br/>FastAPI :8000]
    end
  end
  ING -- schema + pipeline --> PG
  ING -- embeddings --> LMS
  APP -- lexicon load, grammar SQL, vector search, fact rows --> PG
  APP -- chat + query embeddings --> LMS
  PG -. healthy .-> ING -. exit 0 .-> APP
```

Inside a container, `localhost` is the container itself, so the containers read separate URLs:
`LMSTUDIO_DOCKER_BASE_URL` / `OLLAMA_DOCKER_BASE_URL` (default `http://host.docker.internal:1234/v1` / `:11434/v1`, a
server on this machine; set a LAN address for a server on another machine) and, for an external database,
`POSTGRES_DOCKER_HOST`. `/health` checks that the configured chat and embedding models are actually listed by the
server.

## Data pipeline (medallion), run by the `ingest` service

```mermaid
flowchart LR
  SRC[data/conlang<br/>dictionary.csv + .vulgar] --> B[Bronze<br/>data/bronze/lang/date<br/>copy + manifest.json]
  B --> S[Silver<br/>Postgres lexicon + grammar<br/>idempotent upserts]
  S --> SP[Silver snapshot<br/>data/silver/lang/*.parquet]
  SP --> G[Gold - PySpark local mode<br/>data/gold/lang/*]
  G --> LG[Postgres gold schema]
  LG --> E[Embed job<br/>sense_embedding vector 768]
```

| Stage | Code | Notes |
|---|---|---|
| Bronze | `app/pipeline/bronze.py` | SHA-256 manifest; files that haven't changed are not copied again |
| Silver | `app/ingestion/*` (parse → load) | parsers are pure functions; one transaction per language; stale rows deleted; counts saved in `lang.source_meta.counts` |
| Silver snapshot | `app/pipeline/silver_snapshot.py` | pyarrow with explicit types |
| Gold | `app/pipeline/gold_spark.py` | `sense_doc` (window over each lexeme's senses: up to 3 sibling glosses), `gloss_lookup` (join + window rank), `grammar_snippet` (explode tags + group, UDF renders spelling/IPA forms), `lexicon_stats`; repartitioned by `lang_id` |
| Load Gold | `app/pipeline/load_gold.py` | replaces the language's rows in `gold.*` |
| Embed | `app/pipeline/embed.py` | only missing/changed rows (md5 of `embed_text`); checks the vector dimension against `vector(N)` |

Command: `python -m app.pipeline run --lang-code … --lang-name … --dictionary … --vulgar …`. For the Silver stage
alone: `python -m app.ingestion.run_ingestion` (same arguments).

## Data model

Core tables (`db/postgres_schema.sql`): `lang`, `pos`, `lexeme` (one row per dictionary entry; homographs are kept;
`source` = `vulgar` for the export or `supplement` for team-added words),
`sense` (one row per English meaning), `derivation` + `derivation_part` (how words were built), `grammar_rule`
(JSONB, one document per rule), `sense_embedding` (one vector per sense per model). Gold tables:
`db/gold_schema.sql`. Analytics star schema: `db/analytics_schema.sql` (`fact_translation` + `dim_model`,
`dim_prompt`, `dim_date`, with `lang` reused). The design rationale is in
`docs/prototype/reference/RAEJ_Schema_Proposal.pdf`.

## Request flow

```mermaid
flowchart TD
  UI[Web form / POST /api/translate] --> R{router<br/>source_lang}
  R -- en --> EP[English parser<br/>spaCy lemmas + concept-tag groups]
  EP --> RET[Retrieval<br/>1. exact gloss_norm<br/>2. pgvector, sim ≥ 0.80<br/>3. OOV]
  RET -- nothing known --> E422[422: no dictionary words]
  RET --> P1[Prompt: rules + selected grammar<br/>+ entries + OOV]
  R -- target --> FP[Foreign parser<br/>longest-match tokens, affix analysis,<br/>collisions flagged]
  FP --> P2[Prompt: rules + grammar + word analyses]
  P1 --> LLM[LLM gpt-oss-20b<br/>JSON reply, 1 repair retry]
  P2 --> LLM
  LLM --> OUT[translation + notes]
  OUT -- round trip --> R2[translate back]
  OUT --> LOG[(fact_translation)]
```

**At startup** (`app/main.py` lifespan → `app/state.py`), the `LanguageRegistry` (`app/registry.py`) loads the
**lexicon** into memory: `by_gloss` (most specific word first), `by_spelling`, `by_ipa`, multi-word entries, stems.
It refuses to start if the database is empty or its counts (lexemes, senses, and a SQL count of grammar rules) differ
from the last ingest.

**Grammar is read from Postgres on every request** (team decision on `main`, merged in Gate 1;
`app/services/grammar_service.py`). `app/grammar.py`'s `SqlGrammarSource` calls `get_grammar_rules(tags, lang)`
(GIN `concept_tags @>`) once per concept-tag group for the English → target prompt, and `get_all_rules(lang)` once per
request to index affix forms (IPA *and* spelled), collisions and the orthography for the target-language parser.
Nothing is kept between requests, so a re-ingest is visible without a restart. Semantic search also goes to the
database per request.

**English → target:**
1. The parser emits lookup items and **concept-tag groups**, e.g. `["verb","past","1sg","agreement"]`. A grammar
   rule is selected only when all its tags fall inside one group. TYPOLOGY and ORTHOGRAPHY are always included.
2. Retrieval finds candidates, best first, and trims hub words (≥10 senses) to the matched sense plus
   "(also: …, +N more)".
3. The LLM applies the grammar.

**Target → English:** the parser returns every possible reading of each word:

- a dictionary word, or a stem plus up to two affixes;
- only one agreement affix per word;
- each affix must match the stem's word class;
- the vowel conditions are checked on the stem's IPA;
- words that are also affix forms are flagged AMBIGUOUS, never guessed.

The LLM picks a reading using the grammar.

**LLM output:** gpt-oss is a reasoning model. LM Studio and Ollama both return its reasoning in a separate field
that LangChain drops (verified against recorded responses from each, `tests/fixtures/`). `app/llm/reasoning.py` also strips `<think>` and Harmony channel markup in case a server puts them inline.

## HTTP API

| Endpoint | Purpose |
|---|---|
| `GET /` , `POST /translate` | web form and result page with a "How we got this" panel |
| `POST /api/translate` | JSON in: `text`, `source_lang`, `target_lang`, `round_trip`. JSON out: translation, back translation, round-trip score, entries, rules used, OOV, analyses, validity, latency, timings, model |
| `GET /health` | database, registry counts, LLM reachability, embeddings, each reported separately (503 if any fails) |
| `GET /health/live` | liveness only (used by the container healthcheck, so the LLM server being down doesn't restart the app) |
| `GET /docs` | OpenAPI documentation |

Errors: 400 bad input, 422 no dictionary words, 502 unusable model output, 503 LLM unreachable.

## Evaluation

`python -m evaluation.run_eval --provider lmstudio|ollama --tag <name>` runs these metrics over
`evaluation/test_sentences/` and writes `evaluation/results/<name>.json` plus `fact_translation` rows:

- **RT:** round-trip fuzzy score, the primary metric.
- **YV:** real-word rate of the target-language output.
- **E1:** retrieval on vs off, plus the share of outputs with English left in brackets.
- **E2:** accuracy on 200 dictionary words.
- **R@5:** vector recall for 30 synonyms not in the dictionary.
- **LAT:** latency.

## Changes from the original scaffold

| Area | Scaffold | As built | Why |
|---|---|---|---|
| Grammar store | MongoDB | Postgres `grammar_rule` JSONB | one database; small, irregular documents |
| LLM backends | Ollama / LM Studio / OpenAI | LM Studio and Ollama (both tested, same gpt-oss-20b + nomic models), OpenAI (kept, untested) | Ollama was first removed by the team, then brought back so the professor can run it with her own Ollama (Gate 2); one shared OpenAI-compatible adapter |
| Database location | bundled container | bundled, or your own Postgres + pgvector (`docker-compose.external-db.yml`) | the professor runs her own Postgres; `init_db` stops with a clear message if pgvector is missing |
| Vector store | LangChain `PGVector` tables | own `sense_embedding` table + SQL (Q5 pattern) | real foreign keys to `sense`; one vector per sense |
| Foreign parser | LLM-based | rule-based affix analysis + LLM picks the reading | the grammar is regular; analyses are checkable and feed the validity metric |
| Grammar at runtime | (scaffold: in-memory registry) | SQL per request via `grammar_service` | team decision on `main`: always the latest ingest; the LLM dominates latency |
| `init_db` | applies schema | applies in place by default; `--recreate` / `--yes` drop and re-create | compose runs it on every `up`; the team's drop-and-re-create kept as opt-in |
| Python | 3.12 planned | 3.14 | everything (incl. PySpark 4.2, spaCy 3.8) verified on 3.14 |
| Java | OpenJDK 17 planned | OpenJDK 21 | Debian trixie slim images have no 17 |
