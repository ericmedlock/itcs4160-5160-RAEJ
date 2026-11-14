# AGENTS.md

Instructions for AI coding assistants (Claude Code, GitHub Copilot, Cursor, and others) working in this repository.
Explicit instructions from the human in the current chat override this file.

Tradeoff: these rules bias toward caution over speed. For trivial tasks (typo, rename, one-line fix), use judgment.

---

## 0. Load Context Before Anything Else

You do not know what this project is supposed to do until you've read the task. Do not infer requirements from the code, the folder names, or "what projects like this usually have."

Before writing or changing code:

1. **Read the task itself:** the human's request, plus the linked ticket/story if one is given (acceptance criteria, out-of-scope notes).
2. **Read the existing code you are about to touch, and its tests.**
3. **If the scope isn't clear from the task, ask.** Do not substitute your own guess about what the feature or the sprint should include.

The task defines *what* to build. The code is the source of truth for *how it currently works*. Neither one tells you what to build *next*.

## 1. Stay in the Current Sprint

This is the most common failure on this team: building what you predict will be needed later instead of what was asked for now.

- Build only what the current task and current sprint require.
- Future sprints, roadmap items, stretch goals, and the course syllabus are **context, not tasks**. Their existence in a doc is not permission to build them.
- Do not add "preparation" for later work: no stubs, hooks, placeholder classes, extra config keys, unused interfaces, extra DB columns/tables, or dependencies for features that are not in the current sprint.
- If a later-sprint technology or feature seems relevant (a framework, a pipeline, a service), mention it in one line in your summary. Do not implement it.
- If you think the scope is wrong or incomplete, say so and ask. Do not quietly expand it.

The test: could every file and line you changed be justified by pointing at the current task? If not, remove it.

## 2. Think Before Coding

Don't assume. Don't hide confusion. Surface tradeoffs.

Before implementing:

- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them — don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.
- If the request conflicts with the ticket, the Project Context below, or the existing design, point out the conflict and ask which wins. Do not resolve it yourself.

## 3. Simplicity First

Minimum code that solves the problem. Nothing speculative.

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

## 4. Surgical Changes

Touch only what you must. Clean up only your own mess.

When editing existing code:

- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it — don't delete it.

When your changes create orphans:

- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

Do not change schemas, public interfaces, file layout, or dependency versions unless the task requires it — and if it does, say so before doing it.

The test: every changed line should trace directly to the request.

## 5. Don't Guess APIs or Facts

- Before using a library function, check the version actually installed (lockfile / requirements / package manifest) and use that version's API. Do not write code against an API you "remember."
- Do not invent file paths, env var names, table/column names, endpoints, or config keys. Find them in the repo or ask.
- If you can't verify something, say "unverified" rather than presenting it as fact.

## 6. Dependencies, Config, and Secrets

- Do not add a new dependency without asking first. Name it, say why, and say what the no-dependency alternative is.
- Never hardcode or commit secrets, API keys, auth tokens, hostnames of private machines, or passwords. Read them from environment variables / `.env` (which stays git-ignored). If you add a new env var, add it to `.env.example` with a placeholder value.
- Do not edit `.env`, CI config, or deployment config unless asked.

## 7. Goal-Driven Execution

Define success criteria. Loop until verified.

Transform tasks into verifiable goals:

- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan first, and wait for a go-ahead if the plan touches more than a few files:

```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Rules for tests:

- Never weaken, skip, or delete an existing test to make your change pass. If a test seems wrong, say so and ask.
- Run the project's test/lint commands (see Project Context) before declaring done. If you can't run them, say so.

## 8. Git Hygiene

- Work on the human's own branch (see Project Context). Never create a new branch unless the human asks for one.
- Keep diffs small enough for one teammate to review in one sitting.
- Reference the ticket/story key in every commit message (see Project Context for the format).
- Don't commit generated files, local data dumps, model weights, or editor/OS junk.
- Never force-push, rewrite shared history, or commit directly to the main branch unless told to.

## 9. Report When Done

End every task with a short report:

- **Changed:** files and what changed, one line each.
- **Verified:** what you ran (tests, lint, manual check) and the result.
- **Not done / assumptions:** anything you skipped, stubbed, or guessed.
- **Out of scope, noticed:** things you saw that belong to a later sprint or another story — listed, not built.

These guidelines are working if: fewer unnecessary changes in diffs, fewer rewrites due to overcomplication, nothing built ahead of the sprint, and clarifying questions come before implementation rather than after mistakes.

---

## Project Context

**What this project is:** An LLM-based translation app for low-resource and constructed languages that works from a dictionary + grammar reference only (no parallel corpus). The MVP language is Yopowi. The core comparison is a full-context baseline (all language files in the prompt) vs. RAG (only the retrieved words and grammar rules in the prompt).

**Where tasks live:** Jira project **RAEJ** (story keys `SCRUM-<n>`; stories and acceptance criteria).

**Stack:** Python 3.14, FastAPI, LangChain, spaCy, PostgreSQL 16 with pgvector, Nomic Embed (768-d) for embeddings. LLM access via LM Studio **or** Ollama (local, OpenAI-compatible) and the OpenAI API. Sprint 4 adds PySpark in its own Docker service (see "Current sprint" below).

**Commands** (details in ARCHITECTURE.md §10 and README-SPRINT3.md):
- Install / run: `cp .env.example .env`, then `docker compose up -d --build`, then `db/load_db.sh` (adds only what the database is missing; `--check` previews). App at <http://localhost:8000/>.
- Run on the host instead: `pip install -r requirements.txt`, `python -m spacy download en_core_web_sm`, `uvicorn app.main:app --env-file .env --reload`.
- Test: `pytest` (DB tests need `RAEJ_TEST_DSN`; live tests need `RAEJ_LIVE_LMSTUDIO=1` / `RAEJ_LIVE_DB=1`).
- Evaluate: `python -m evaluation.run_eval --prompts v1,v2 --runs 3`.
- Lint/format: none configured.

**Layout:** See [ARCHITECTURE.md](ARCHITECTURE.md) for components, data model, runtime flow, and what is implemented vs. stubbed. Read it before changing code.

**Conventions:**
- Schema naming: the language table/column is `lang` / `lang_id`. Follow it everywhere; don't introduce `language` / `language_id`.
- Branches: each person works on their own named branch: `eric`, `ryan`, `justin`, `alec`. No per-story branches. Eric keeps these branches in sync with `main`; pull yours before starting work.
- Commits: start the message with the Jira key, e.g. `SCRUM-109: clean lexemes in Silver`.
- Merge policy: each story merges to `main` (PR from your branch) as soon as it is done and reviewed by one teammate. Not batched at sprint end.

**Decisions already made (don't relitigate without asking):**
- The LLM provider must be switchable between LM Studio and Ollama via config. The professor will run this herself with her own Postgres and Ollama + Qwen, so nothing may assume LM Studio or a specific team machine.
- Grammar/affix handling is LLM-only (rules go in the prompt). Do not build a rule-based grammar engine unless the current task explicitly asks for it.
- Grammar rules are fetched with SQL queries at runtime. Do not add an in-memory startup registry or cache layer.
- Evaluation is round-trip: translate reference sentences forward and back, fuzzy-match against the original.

**Explicitly not used / rejected:**
- MongoDB (removed from the architecture).
- TypeDB for grammar rules (considered and rejected).
- Fine-tuning / transfer training (dropped; RAG is the deliverable).
- Spark / PySpark outside `app/pipeline/` and the `spark` Docker service. Inside them, build only what the Sprint 4 stories below ask for.
- LLM routing (LLMRouter) is an optional late stretch goal. Don't build it unless the current task explicitly asks for it.

**Secrets and environment:**
- LM Studio auth key, Tailscale Funnel URL, and LAN addresses live in the team's shared Drive. Never put them in code, commits, logs, or test fixtures. Read them from env vars; keep `.env.example` current.

**Reference code:**
- The `finished_prototype` branch is a reference model, not a spec. Don't copy or port code from it unless the task explicitly asks; it is ahead of the sprint and will pull you out of scope.

---

## Current sprint: Sprint 4 (Spark + predictive AI)

**Where things stand (Sprint 3, done and on `main`):**
- **Translation both ways.**
  - English → Yopowi uses RAG: the spaCy parser, then an exact-match → vector-search lookup cascade, then the LLM.
  - Yopowi → English is preliminary: whole-word lookup plus a crude stem finder.
  - Both are served by the web UI at `/` and by `POST /api/translate`.
- **Database:** 3,037 lexemes (3,015 + 22 supplement), 4,424 senses, 72 grammar rules (68 parsed + 4 team conventions).
  - One Nomic vector per sense.
  - `SIMILARITY_THRESHOLD` is 0.69 for LM Studio and 0.68 for Ollama.
- **Tested model:** gpt-oss:20b with Nomic embeddings, and at least 8192 tokens of context.
- **Gold set:** `data/gold_set.json` holds the 25 reviewed sentences. The 75 drafts are in `gold_sentences_test_set_pre_review.json` (unreviewed).

**Sprint 4 goal: the course minimum, nothing beyond it.**
- Bronze/Silver/Gold in Spark: raw data loaded, cleaned and joined, aggregated into a model-ready dataset.
- At least one Spark SQL query.
- One Spark ML model with a train/test split, a metric and sample predictions.
- Record counts, query outputs and the metric written down.
- An updated architecture.

**Stories and owners.** Each person owns their files; don't edit someone else's layer. Each story's Jira description holds its acceptance criteria.

| Story | Owner | Owns | Reads → writes |
|---|---|---|---|
| SCRUM-107 Spark setup, Bronze, runner | Eric | `app/pipeline/spark.py`, `bronze.py`, `__main__.py`, Spark Docker service | `data/conlang/` → `data/spark/bronze/<lang>/` + `evaluation/results/sprint4/record_counts.json` |
| SCRUM-109 Silver (clean + join) | Ryan | `app/pipeline/silver.py` | Bronze / `data/conlang/` → `data/spark/silver/<lang>/<table>/` (lexeme, sense, derivation, derivation_part, grammar_rule; columns as in `db/postgres_schema.sql`) |
| SCRUM-110 Gold + Spark SQL | Justin | `app/pipeline/gold.py`, `sql_queries.py` | Silver → `data/spark/gold/<lang>/pos_features/`, `lexicon_stats/`, `word_language/` (added for SCRUM-134); `evaluation/results/sprint4/spark_sql.md` |
| SCRUM-134 Spark ML word-language classifier (Yopowi vs English; replaced the POS classifier, which scored below its baseline) | Alec | `app/pipeline/model.py` | `word_language` → `evaluation/results/sprint4/model_results.md`, `model_metrics.json`; weights → `app/services/word_language_<lang>.json` (used by `/api/detect-language`) |
| SCRUM-114 Sprint 4 report, SCRUM-132 ARCHITECTURE.md | Eric | docs | — |

**Interfaces:**
- Signatures: `run_bronze/run_silver/run_gold(lang_code, spark) -> dict` (row counts) and `run_model(lang_code, spark) -> dict` (metrics).
- Runner: `python -m app.pipeline run --lang-code yopowi [--layers bronze,silver,gold,model]`.
- Never hard-code the language name; take `lang_code`.

**Spark decisions (don't relitigate):**
- **Runs in Docker**, so it works the same on Windows, macOS and Linux. The `spark` service in `docker-compose.yml` has `profiles: ["pipeline"]`, so plain `docker compose up` doesn't start it.
  - Run the pipeline: `docker compose --profile pipeline run --rm spark python -m app.pipeline run --lang-code yopowi`
  - Run its tests: `docker compose --profile pipeline run --rm spark pytest -m spark`
- **Versions, inside that image only:** Java 11 (Temurin), Spark/PySpark 3.5.0, Python 3.11 (`app/Dockerfile.spark`).
  - Java and Spark match the course HDFS playground (`apache/spark:3.5.0`, Temurin 11). The instructor's cloud uses JDK 8 or 11; don't move to 17 or newer.
  - Python stays 3.11, not the playground's 3.8: `app.models.schemas` (pydantic, `str | None`) can't import on 3.8.
  - Setup steps for teammates are in `DEV-README-SPRINT4.md`.
  - The app keeps Python 3.14.
  - Spark packages go in `requirements-spark.txt`, not `requirements.txt`.
  - Don't write Python 3.12+-only syntax in `app/pipeline/` or in the modules it imports.
- **Local mode by default and the only tested setting.** No streaming, no Delta, no cluster or HDFS code.
  - `SPARK_MASTER` (default `local[*]`), `SPARK_INPUT_ROOT` (default `data/conlang`) and `SPARK_OUTPUT_ROOT` (default `data/spark`) come from `.env`, so the instructor can point the pipeline at her own setup.
  - `hdfs://` roots are refused.
  - Running on a cluster isn't supported yet; `DEV-README-SPRINT4.md` lists what it would take.
- **Output goes under `data/spark/`** (git-ignored), never `data/gold/` (it holds the committed `baseline_context.txt`). Results go in `evaluation/results/sprint4/`.
- **The pipeline doesn't read from or write to Postgres.** `run_ingestion.py` stays the Postgres loader.
  - If your upstream layer isn't merged yet, build a temporary input from the `app.ingestion` parse functions on `data/conlang/`, or from a small hand-made DataFrame.
- **Imports:** `app/pipeline/` may import the `app.ingestion` parse modules and `app.models.schemas` (they need `pydantic`; `load_conventions.py` also imports `psycopg2` at module level). It must not import FastAPI, spaCy, LangChain or the services.
- **Tests:** mark Spark tests `@pytest.mark.spark` and skip them when pyspark or Java is missing, so the normal host `pytest` stays green.

**Data gotchas:**
- The dictionary CSVs start with a UTF-8 BOM, so the first column can come out as `﻿Yopowi`.
- `Yopowi.vulgar` is one JSON settings blob.
  - The words are a single text field, `words.value`, one line per entry, e.g. `abandon, desert : v = jaʧ`. `derivedWords.value` has the same layout.
  - The grammar rules and derivational affixes also come from this file, not from `YopowiGrammar.html`.
- The parse functions take file paths, not DataFrames: `parse_dictionary_source`, `parse_derivations` and `prepare_supplement` in `parse_dictionary.py`; `parse_grammar_source` in `parse_grammar.py`; `read_conventions` in `load_conventions.py`. `app/ingestion/run_ingestion.py` shows how they're called. Reuse them; don't rewrite them.
- Part-of-speech values look like `n.`, `v.`, `adj.` in the CSV. The model keeps only n / v / adj, and nouns are about 60% of those.

**Deferred to Sprint 5, don't build now:** SCRUM-108 (scalability write-up, Spark at 10×/100×), SCRUM-112 (Yopowi → English morphology + round-trip evaluation), SCRUM-127 (full-context vs. RAG benchmark), wiring `grammar_concepts.select_rules` into the router.
