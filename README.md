# RAEJ: translating low-resource languages from just a dictionary and a grammar

ITCS 4160/5160 Databases and Cloud for AI, UNC Charlotte, Fall 2026 · Team 1

**Showcase materials:** [poster (PDF)](presentation/Team1_Poster.pdf) ·
[demo video, 64 s](evaluation/results/sprint5/ui_tests/demo_backup.mp4) · [all presentation files](presentation/) ·
[sprint reports](docs/sprints/)

Contents: [1 Project Overview](#1-project-overview) · [2 System Architecture](#2-system-architecture) ·
[3 Data and Database](#3-data-and-database) · [4 AI Integration](#4-ai-integration) ·
[5 Evaluation and Results](#5-evaluation-and-results) · [6 Setup and Deployment](#6-setup-and-deployment) ·
[7 Limitations and Future Work](#7-limitations-and-future-work) · [8 Team Contributions](#8-team-contributions) ·
[9 Using the app](#9-using-the-app) · [10 Running the tests and evaluations](#10-running-the-tests-and-evaluations) ·
[11 Troubleshooting](#11-troubleshooting) · [12 Repository layout and links](#12-repository-layout-and-links)

## 1. Project Overview

**The problem.** Mainstream machine translators learn from millions of paired sentences. Most heritage,
Indigenous and constructed languages will never have that data, so they get no translation tools, even
when a dictionary and a grammar exist. A learner who wants to write one sentence has to search the
dictionary and the grammar by hand.

**What RAEJ does.** RAEJ translates between English and such a language using only its dictionary and
grammar reference, with no parallel corpus and no fine-tuning. For each sentence it looks up the
dictionary words and selects the grammar rules it needs in PostgreSQL (pgvector for meaning-based
matches), and gives only that context to an LLM (retrieval-augmented generation, RAG). The page shows the
translation together with its evidence: which words were found and how, which rules the model was given,
and which words are unknown. Unknown words are flagged, never invented. The MVP language is **Yopowi**, a
constructed language from Vulgar Lang. English → Yopowi is the main direction; Yopowi → English works
but is preliminary. A Spark pipeline prepares the data and trains the model that detects which language
the user typed.

**Target users:** language learners, language communities and conlang creators. Stakeholders: language
preservation groups, linguists and educators.

**Team 1:** Eric Medlock (project lead), Ryan Brown, Justin Maccreery, Alec Pike. Instructor: Dr. Qiong Cheng.

## 2. System Architecture

![RAEJ system architecture](docs/architecture_sprint4.png)

Diagram source: [docs/architecture_sprint4.dot](docs/architecture_sprint4.dot). Full component list, data
model and runtime flow: [ARCHITECTURE.md](ARCHITECTURE.md).

| Component | What it does | Where |
|---|---|---|
| Source files | The Yopowi dictionary, grammar and 4 team conventions, exported from Vulgar Lang | `data/conlang/` |
| Loaders (offline) | Parse and normalize the sources into Postgres; embed every English sense with Nomic Embed | `app/ingestion/`, `db/load_db.sh` |
| PostgreSQL 16 + pgvector | Lexicon, grammar rules, 768-d vectors, and a log row per translation | `db/` |
| Spark pipeline (offline) | Bronze → Silver → Gold Parquet, 3 Spark SQL queries, and the Spark ML word-language classifier | `app/pipeline/` |
| FastAPI app | Web page and JSON API; router, parsers, retrieval, prompt builder, translator, output check | `app/` |
| LLM and embedding server | gpt-oss-20b and Nomic Embed, served by LM Studio or Ollama (OpenAI's API also works) | outside the stack |

**Data flow of one request** (English → Yopowi):

```mermaid
flowchart LR
    U[Browser] -- "POST /api/translate (JSON)" --> R[Router]
    U -- "POST /api/detect-language" --> D[Language detector<br/>Spark ML weights]
    R --> P[spaCy parser<br/>lemmas + POS]
    P --> L[Lookup per word:<br/>exact gloss → pgvector]
    L <-- "SQL + vector search" --> DB[(PostgreSQL<br/>+ pgvector)]
    R --> G[Grammar rule selection<br/>by concept tags]
    G <-- SQL --> DB
    L --> B[Prompt builder:<br/>retrieved words + rules]
    G --> B
    B -- "prompt (HTTP)" --> M[LLM server<br/>gpt-oss-20b]
    M -- "JSON reply" --> C[Output check:<br/>unknown, unverified, missing words]
    C -- "one fact_translation row" --> DB
    C -- "translation + evidence (JSON)" --> U
```

Yopowi → English follows the same path with a Yopowi parser (whole-word and stem lookup by spelling) and
every grammar rule instead of a selected subset. Offline, the loaders fill Postgres from `data/conlang/`;
the Spark pipeline reads the same files and writes the classifier weights the app uses
(`app/services/word_language_yopowi.json`). No Spark runs at request time.

## 3. Data and Database

**Data sources** (all in `data/conlang/`; one Vulgar Lang project exported 2026-09-26, plus team files):

| Source | Format | Size | Used for |
|---|---|---|---|
| `YopowiDictionary.csv` | CSV (UTF-8 with BOM) | 3,015 words | The dictionary |
| `Yopowi.vulgar` | JSON (Vulgar Lang project file) | 68 grammar rules, 347 derivations | Grammar, affixes and derived words; source of truth |
| `YopowiSupplement.csv` | CSV, team-written | 22 words | Function words the dictionary lacks |
| `yopowi_conventions.json` | JSON, team-written | 4 rules | Gaps in the grammar (possessive, future, question, …) |
| `data/gold_set.json` | JSON pairs, team-written | 25 reviewed sentences | The test set (reviewed by two teammates) |

Sprint 1 profiling found no missing values or duplicate rows, but 67 homographs, 600 English senses that
map to more than one Yopowi word, and grammar prefixes that collide with dictionary words
([Sprint 1 report](docs/sprints/Sprint1_Report.docx)).

**Database choice: PostgreSQL 16 with pgvector.** One database holds the relational lexicon, the grammar
rules as JSONB documents, and the vectors, so a lookup can combine an exact SQL match with a vector search
in one place and one transaction. JSONB with GIN indexes fits grammar rules, whose shapes differ by kind.
pgvector's HNSW index keeps vector search fast: at 10× the data, retrieval took 4% longer. MongoDB and
TypeDB were considered and dropped: one Postgres covers documents, relations and vectors, and the
instructor can run it with her own Postgres.

**Main schema** (diagram and columns: [docs/database_schema.md](docs/database_schema.md); DDL:
[db/postgres_schema.sql](db/postgres_schema.sql), [db/analytics_schema.sql](db/analytics_schema.sql)):

```text
lang ─┬─< lexeme ─< sense ─< sense_embedding   (vector(768), HNSW cosine)
      │     │  └─< derivation ─< derivation_part
      │     └── pos
      └─< grammar_rule   (kind, rule_key, concept_tags TEXT[], doc JSONB)

fact_translation >── dim_model, dim_prompt, dim_date, lang   (one row per translation)
```

Yopowi: 3,037 lexemes, 4,424 senses, 4,424 vectors per embedding model, 72 grammar rules (68 from the
grammar + 4 team conventions). Every table is keyed by `lang_id`, so a second language is new rows, not a
new schema.

**Spark pipeline** (`app/pipeline/`, Spark 3.5 in its own container): Bronze (raw rows) → Silver (5 cleaned,
joined tables matching the Postgres schema) → Gold (`pos_features` 2,802, `lexicon_stats` 11,
`word_language` 6,465 rows), with 3 Spark SQL queries. Record counts and query outputs are in
[evaluation/results/sprint4/](evaluation/results/sprint4/).

## 4. AI Integration

| Model or service | Role | How it connects to the data |
|---|---|---|
| **gpt-oss-20b** (LLM), via LM Studio or Ollama | Writes the translation | Its prompt holds only the retrieved dictionary entries and the selected grammar rules (RAG); no hand-coded grammar engine |
| **Nomic Embed v1.5** (768-d) | Meaning-based word lookup | One vector per dictionary sense in `sense_embedding`; an English word with no exact gloss match is matched by cosine similarity (cutoff `SIMILARITY_THRESHOLD`, 0.69 LM Studio / 0.68 Ollama) |
| **spaCy** `en_core_web_sm` | English lemmas and parts of speech | Decides which words to look up and how (function words go to the grammar) |
| **Grammar rule selection** | Picks the rules a sentence needs | SQL on `grammar_rule.concept_tags`; about 20 of 72 rules per sentence, 43% smaller prompts with no loss in quality |
| **Spark ML** word-language classifier | Detects whether the user typed English or Yopowi and sets the direction toggle | Logistic regression on character 2- and 3-grams, trained on Gold `word_language`; weights exported to JSON, read by the app |

The LLM provider is a `.env` setting (`LLM_PROVIDER` = `lmstudio`, `ollama` or `openai`) behind one
OpenAI-compatible client; no model name is hard-coded. Every call uses temperature 0 and seed 42.
Prompts ask for a JSON reply.

**Incorrect or unsupported AI responses:**

- **Unknown words are flagged, not invented.** A word with no dictionary or vector match is sent to the model
  as unknown; the model writes `[UNK:word]` and the page lists it under *Not found by the lookup*. Words the
  model itself says it has no translation for are listed as *Flagged by the model as unknown*.
- **Output check.** After every reply, the app compares the output with the retrieved words. An output word
  that is neither a retrieved word nor a grammar form is shown as *unverified*; a retrieved word the model
  left out is shown as *missing*. The user sees the warning, not a silent guess. (`OUTPUT_CHECK_RETRY=true`
  optionally asks the model once more.)
- **Malformed replies.** If the reply isn't valid JSON, the app retries once, then returns a flagged result
  (`is_fallback: true`, `fallback_code: llm_bad_reply`) instead of a broken translation.
- **Outages and refusals.** LLM down → 503 `llm_unavailable`; a request the LLM server refuses (HTTP 400,
  e.g. a prompt longer than the model's loaded context) → `llm_rejected` with the likely cause; database
  down → 503 `retrieval_unavailable`; bad input (empty, over 500 characters) → 422. In 6 failure tests there were 0 crashes, and the app recovered from a Postgres restart
  without a restart of its own.
- **Wrong direction.** If the text looks like the other language than the toggle says, the page warns and
  waits for the user.
- **Traceability.** Every translation shows its evidence (words, how each was found, rules given) and writes
  one `fact_translation` row for evaluation.

## 5. Evaluation and Results

**How we tested.** A gold set of 25 reviewed English–Yopowi sentence pairs (`data/gold_set.json`), each
translated through the real API in both directions. We measure:

- **Word F1:** overlap of output words with the reference words, 0 to 1 (1 = the same words).
- **chrF++:** character n-gram F-score with word bigrams, **on a 0–100 scale** (100 = identical to the
  reference, 0 = nothing in common). It gives partial credit for a word with a wrong affix, which word F1
  doesn't. For scale, in our runs: RAG scores 57–68, with most words right and errors in affixes or word
  order; full context scores 19, where most of the sentence is wrong.
- **Exact match** and **same words, other order** (counts of 25).
- **Latency** per request and per stage, tokens in and out, and repeatability across runs.

Plus system tests (performance, 10× data, failure cases), 12 automated Playwright browser tests, a
fresh install from this README alone, and the Spark ML model's test-set metrics.

**Official results** (2026-11-22, LM Studio gpt-oss-20b, parallel = 1, the 25 gold sentences):
[official_en.json](evaluation/results/official_en.json), [official_reverse.json](evaluation/results/official_reverse.json).

| Direction | Word F1 (0–1) | chrF++ (0–100) | Exact | Same words, other order | Sentences with [UNK] |
|---|---|---|---|---|---|
| English → Yopowi | 0.821 | 67.5 | 3 / 25 | 2 | 2 |
| Yopowi → English | 0.758 | 67.0 | 3 / 25 | 0 | 0 |

Median latency 3.9 s per sentence (p95 6.7 s). 25 / 25 English → Yopowi and 24 / 25 Yopowi → English
sentences translated.

**RAG vs. the whole dictionary in the prompt** (SCRUM-127, 2026-11-20, 25 sentences × 3 runs;
[write-up](evaluation/results/scrum127_final_writeup.md)):

| | RAG | Full context |
|---|---|---|
| chrF++ (0–100) | 56.9 | 18.7 |
| Word F1 (0–1) | 0.775 | 0.278 |
| Prompt tokens (mean) | 1,177 | 27,508 (23× more) |
| Median latency | 2.8 s | 9.7 s (3.4× slower) |

**Other results:**

| Test | Result | Source |
|---|---|---|
| Grammar rule selection (SCRUM-136) | About 20 rules per sentence instead of 44: prompts 43% smaller, word F1 0.748 → 0.775 (no loss) | [scrum136_rule_selection.md](evaluation/results/scrum136_rule_selection.md) |
| Where time goes (SCRUM-117) | The LLM call is about 99% of a request; parse + retrieval + prompt under 0.1 s | [system_eval.md](evaluation/results/sprint5/system_eval.md) |
| 10× the dictionary | Retrieval +4% (102.6 → 107.1 ms median) | same |
| Failure cases | 6 / 6 handled (LLM down, wrong key, Postgres down, empty, 2,000 characters, all-unknown words), 0 crashes | same |
| Browser tests | 12 / 12 pass (Playwright) | [ui_test_report.md](evaluation/results/sprint5/ui_tests/ui_test_report.md) |
| Spark ML language classifier | Accuracy 0.978, weighted F1 0.978 vs. a 0.548 majority baseline (1,225 test words) | [model_results.md](evaluation/results/sprint4/model_results.md) |

The app's **Results** page (`/results`) shows all of these, read from the committed result files.

**What worked:** RAG beat full context on every measure; rule selection cut prompts without hurting
quality; unknown words are flagged instead of invented; the stack handled every failure case; the language
classifier is accurate enough to set the direction automatically; a teammate-style fresh install from the
README worked end to end.

**What didn't:**

- The first Spark ML model (a part-of-speech classifier) scored below its baseline, so we replaced it with
  the word-language classifier.
- Vector search finds synonyms poorly: recall@1 was 0.20 on our synonym probes, so many non-dictionary
  words end up unknown.
- Output only repeats exactly when the model server runs one request at a time (parallel = 1); with
  parallel > 1 the same sentence can translate differently even at temperature 0 with a seed.
- Exact matches stay low (3 of 25): the model often picks a valid but different word or word order.
- A wrong API key shows "LLM server unreachable", the same message as a server that is down.
- These are 25 sentences, one language and one model, and the system was tuned on the same 25 sentences,
  so the numbers are preliminary.

## 6. Setup and Deployment

The system runs as Docker Compose services (`postgres` with pgvector, `python-app`; `spark` on demand)
plus an LLM server (LM Studio or Ollama) on the host. Postgres can instead be any Postgres 16 + pgvector
server, for example on AWS EC2, set in `.env` (section 6.4).

**Dependencies:** Docker with Compose, an LLM server (Ollama or LM Studio) with gpt-oss-20b and Nomic Embed,
Python 3.10+ on the host for `db/load_db.sh`. Python packages are pinned in `requirements.txt` (app),
`requirements-spark.txt` (Spark image) and `requirements-e2e.txt` (browser tests); the Docker images install
them for you.

**Environment variables** (copy `.env.example` to `.env`; `.env` is git-ignored and never committed;
`.env.example` documents every setting):

| Variable | Purpose |
|---|---|
| `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Database connection |
| `LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY` | Chat model: `lmstudio`, `ollama` or `openai`; the key only if the server needs one |
| `EMBED_PROVIDER`, `EMBED_MODEL`, `EMBED_BASE_URL`, `EMBED_API_KEY` | Embedding model |
| `DOCKER_LLM_BASE_URL`, `DOCKER_EMBED_BASE_URL` | How the app container reaches the LLM on the host |
| `SIMILARITY_THRESHOLD` | Vector-match cutoff: 0.69 LM Studio, 0.68 Ollama |
| `LLM_TEMPERATURE`, `LLM_SEED`, `LLM_TIMEOUT_SECONDS` | 0, 42, 120 s |
| `SPARK_MASTER`, `SPARK_INPUT_ROOT`, `SPARK_OUTPUT_ROOT` | Spark pipeline (section 6.5) |

The step-by-step install follows.

### 6.1 Requirements

- **Docker** with Docker Compose (Docker Desktop on macOS/Windows; Docker Engine + the Compose plugin on Linux).
- **An LLM server on the same machine:** [Ollama](https://ollama.com) or [LM Studio](https://lmstudio.ai).
- **Python 3.10 or newer** on the host, for `db/load_db.sh` (it makes its own small virtualenv). The
  host test suite needs Python 3.14.
- **Git** and `curl`.
- **Memory and disk:** gpt-oss-20b needs about 13 GB of RAM (or unified/GPU memory) while loaded; plan
  for 16 GB free. Disk: about 13 GB for the model, 2 GB for the app and Postgres images, 1.3 GB more
  for the optional Spark image.
- **Tested on** macOS (Apple Silicon, 48 GB). Linux: Ollama must listen on all addresses (section 6.3 step 3).
  Windows: the Docker steps are the same; not tested end to end by us.

Ports: the app on **8000**, Postgres on **5432** (both changeable, step 2 of section 6.3).

### 6.2 Tested models

- **Chat model: gpt-oss-20b only**, with **Nomic embeddings** (`nomic-embed-text` in Ollama,
  `text-embedding-nomic-embed-text-v1.5` in LM Studio). Smaller models (e.g. llama3.2 3B) are untested
  and tend to drop or invent words, so they are not a fair test of the app.
- **Context:** at least **8192** tokens (RAG prompts are 2–3k tokens, plus 1–4k of model reasoning).
  The full-context baseline (`mode: "full"`) needs **40960**.
- **Repeatable outputs need parallel = 1.** With parallel > 1, batched decoding changes outputs from run
  to run even at temperature 0 with a seed.
  - LM Studio (verified): `lms load openai/gpt-oss-20b -c 40960 --parallel 1`. Check with `lms ps`
    (the PARALLEL column must say 1); a restarted LM Studio engine can come back with parallel 4.
  - Ollama (**untested**): `OLLAMA_NUM_PARALLEL=1` set before starting the server.
- Every LLM call sends `LLM_TEMPERATURE` (0) and `LLM_SEED` (42).

Results with these settings: section 5.

### 6.3 Full rebuild from scratch

Run every command from the repo root. Shown for Ollama, with the LM Studio alternative where it differs.

#### Step 1. Clone

The repository is private; you need collaborator access.

```bash
git clone https://github.com/ericmedlock/itcs4160-5160-RAEJ.git
cd itcs4160-5160-RAEJ
```

#### Step 2. Settings (`.env`)

```bash
cp .env.example .env
```

Open `.env` in an editor and **change these existing lines** (don't add second copies: some tools read
the first value, others the last).

For **Ollama**:

```bash
LLM_PROVIDER=ollama
LLM_MODEL=gpt-oss:20b
SIMILARITY_THRESHOLD=0.68
```

and add:

```bash
EMBED_PROVIDER=ollama
```

For **LM Studio** instead:

```bash
LLM_PROVIDER=lmstudio
LLM_MODEL=openai/gpt-oss-20b
SIMILARITY_THRESHOLD=0.69
```

and add (the app container reaches LM Studio on the host through these):

```bash
EMBED_PROVIDER=lmstudio
DOCKER_LLM_BASE_URL=http://host.docker.internal:1234/v1
DOCKER_EMBED_BASE_URL=http://host.docker.internal:1234/v1
# Only if LM Studio's server requires an API key:
# LLM_API_KEY=...
# LMSTUDIO_API_KEY=...
```

Keep the `POSTGRES_*` lines (`POSTGRES_HOST=localhost` is right: inside Docker it is replaced).
`.env.example` documents every other setting. `.env` is git-ignored; never commit it.

**If port 8000 or 5432 is already in use:** change the left-hand port in `docker-compose.yml`
(e.g. `"5433:5432"` or `"8001:8000"`). For a new Postgres port also set `POSTGRES_PORT=5433` in `.env`:
`db/load_db.sh` runs on the host and connects through it (otherwise it loads whatever Postgres is on
5432). For a new app port, open `http://localhost:<port>/` instead of 8000 below.

#### Step 3. Get the models

**Ollama:**

```bash
ollama pull gpt-oss:20b
ollama pull nomic-embed-text
```

Then start the Ollama server with enough context (on macOS quit the menu-bar app first):

```bash
OLLAMA_CONTEXT_LENGTH=8192 ollama serve
```

- Linux: add `OLLAMA_HOST=0.0.0.0` (the app container can't reach 127.0.0.1); with systemd, put both
  variables in `sudo systemctl edit ollama` (`Environment="OLLAMA_CONTEXT_LENGTH=8192"`,
  `Environment="OLLAMA_HOST=0.0.0.0"`), then `sudo systemctl restart ollama`. Don't expose port 11434
  to the internet.
- Optional, for repeatable outputs (untested): add `OLLAMA_NUM_PARALLEL=1`.
- After the first translation, `ollama ps` should show `gpt-oss:20b` with `CONTEXT` 8192 or more.

**LM Studio:** download `openai/gpt-oss-20b` and `text-embedding-nomic-embed-text-v1.5` in LM Studio,
start its server (port 1234), then:

```bash
lms load openai/gpt-oss-20b -c 40960 --parallel 1
lms ps          # PARALLEL 1, CONTEXT 40960
lms ls          # the embedding model must show LOADED (load it in LM Studio if not)
```

#### Step 4. Build and start the app and the database

```bash
docker compose up -d --build
docker compose ps                 # postgres "healthy", python-app "Up"
```

The first build takes a few minutes (it installs the English parser model). A new database volume
loads `db/raej_demo_seed.sql` (schema, dictionary, grammar) automatically.

#### Step 5. Load the rest of the data

```bash
db/load_db.sh
```

It adds what the seed lacks: the team grammar conventions and one Nomic vector per dictionary sense
(about a minute for the 4,424 senses). A long list of "Ambiguous base of ..." warnings is normal. It
must end with:

```text
Verifying ...
  pos                  12
  lexeme (vulgar)      3015
  lexeme (supplement)  22
  sense                4424
  grammar_rule         72
  convention rules     4
  sense_embedding      4424
  vectors for ollama/nomic-embed-text: 4424 of 4424 senses
OK: database is up to date.
```

(With LM Studio the vector line names `lmstudio/text-embedding-nomic-embed-text-v1.5`.) **72 grammar
rules** = 68 from the grammar source + 4 team conventions. Check again at any time, without changing
anything:

```bash
db/load_db.sh --check
```

Expected (each line ends in `-> skip` when nothing is missing):

```text
  schema:      up to date -> skip
  dictionary:  3037 words, 68 grammar rules, source files unchanged -> skip
  conventions: all 4 up to date -> skip
  embeddings:  ollama/nomic-embed-text: 4424 of 4424 senses -> skip
```

#### Step 6. Open the app

- <http://localhost:8000/> is the translator.
- <http://localhost:8000/health> must show `"postgres": true`, `"llm": true` and your model name.
  (`"llm": true` only means the LLM server answers; it also shows for the `.env.example` placeholder
  model, so check the `model` value.)
- <http://localhost:8000/docs> is the API, <http://localhost:8000/lookup> a single-word lookup (no LLM).

#### Step 7. Try it

Click an example button, e.g. **English → Yopowi: You all ran to the tree.**, then **Translate**.
Expected: `tsi itkimbikhsa ughotte mbil`. Click **Yopowi → English: Tsi itkimbikhsa ughotte mbil.**
and translate it back. The first translation can take up to a minute while the model loads; after
that a few seconds per sentence.

From the command line:

```bash
curl -s -X POST http://localhost:8000/api/translate \
  -H 'Content-Type: application/json' \
  -d '{"text": "My mother will buy a blue umbrella at the market.", "direction": "en_to_target", "lang": "yopowi"}'
```

`direction` is `en_to_target` or `target_to_en`; `text` is 1–500 characters; `mode` is `rag`
(default) or `full`. The reply has `translated_text`, the words and rules used, `latency_ms` and
`timings_ms`; a request that can't be translated returns 200 with `is_fallback: true` and a
`fallback_reason`, 422 for bad input, 503 when the database or LLM is unreachable.

Stop with `docker compose down` (the data is kept).

### 6.4 Rebuild an existing install

```bash
git pull
docker compose up -d --build      # rebuild the app image with the new code
db/load_db.sh                     # safe to re-run: adds only what's missing or changed
```

Re-run `db/load_db.sh` after any pull that changes `data/conlang/` (dictionary, grammar, conventions),
the schema in `db/`, or after you switch embedding provider (it then embeds for the new model). It
never drops data; `db/load_db.sh --check` shows what it would do.

**Reset the database** (deletes everything in it; the next start reloads the seed):

```bash
docker compose down -v
docker compose up -d --build
db/load_db.sh
```

`db/load_db.sh --rebuild` instead drops and re-creates the RAEJ tables in place (it asks first).

**Your own Postgres instead of Docker** (needs pgvector): set `POSTGRES_HOST`, `POSTGRES_PORT`,
`POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` in `.env`, then:

```bash
db/load_db.sh
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m spacy download en_core_web_sm
uvicorn app.main:app --env-file .env --port 8000
```

Outside Docker the app talks to the LLM at the provider's default URL (Ollama
`http://localhost:11434/v1`, LM Studio `http://localhost:1234/v1`); the `DOCKER_*` settings are not used.

### 6.5 Optional: Spark pipeline

A PySpark Bronze/Silver/Gold pipeline, three Spark SQL queries and a Spark ML model (the word-language
classifier the page uses for auto-detect), in a `spark` container: Java 11 (Temurin), Spark 3.5.0,
Python 3.11. Docker is the only requirement; the pipeline reads `data/conlang/` directly and doesn't
use Postgres. The service has the profile `pipeline`, so plain `docker compose up` doesn't start it.

Linux only, if `id -u` isn't 1000 (so files the container writes are yours):

```bash
echo "UID=$(id -u)" >> .env && echo "GID=$(id -g)" >> .env
```

Build and check the image:

```bash
docker compose --profile pipeline build spark
docker compose --profile pipeline run --rm spark java -version          # openjdk version "11.…"
docker compose --profile pipeline run --rm spark python -c "import pyspark; print(pyspark.__version__)"   # 3.5.0
```

Run all layers (Bronze → Silver → Gold → model, about 20 s):

```bash
docker compose --profile pipeline run --rm spark python -m app.pipeline run --lang-code yopowi
```

Expected record counts:

```text
layer   dataset          rows
------  ---------------  ----
bronze  dictionary       3015
bronze  supplement         22
bronze  vulgar_lines     3000
bronze  conventions         4
silver  lexeme           3037
silver  sense            4424
silver  derivation        347
silver  derivation_part   654
silver  grammar_rule       72
gold    pos_features     2802
gold    lexicon_stats      11
gold    word_language    6465
model   train_rows       5240
model   test_rows        1225
```

Single layers, in pipeline order (each reads the previous layer's output):
`--layers bronze`, `--layers silver,gold`, `--layers model`. Re-running is safe.

Spark SQL queries (needs Silver and Gold):

```bash
docker compose --profile pipeline run --rm spark python -m app.pipeline.sql_queries --lang-code yopowi
```

The model layer trains a logistic-regression classifier on character 2- and 3-grams (80/20 split).
Expected: accuracy 0.978, weighted F1 0.978, majority-class baseline 0.548. Its weights go to
`app/services/word_language_yopowi.json`, which the app reads on every request (no restart needed).
Detection as an API:

```bash
curl -s -X POST http://localhost:8000/api/detect-language \
  -H "Content-Type: application/json" \
  -d '{"text": "Kid chakhipkhe ngahki.", "lang": "yopowi"}'
```

Spark tests: `docker compose --profile pipeline run --rm spark pytest -m spark`.

| Output | Location |
| --- | --- |
| Bronze / Silver / Gold Parquet | `data/spark/` (git-ignored) |
| Record counts | `evaluation/results/sprint4/record_counts.json` |
| Spark SQL queries and output | `evaluation/results/sprint4/spark_sql.md` |
| Model metrics, confusion matrix, sample predictions | `evaluation/results/sprint4/model_results.md`, `model_metrics.json` |
| Pipeline code | `app/pipeline/` |

Settings (in `.env`; only the defaults are tested): `SPARK_MASTER` (`local[*]`), `SPARK_INPUT_ROOT`
(`data/conlang`), `SPARK_OUTPUT_ROOT` (`data/spark`). `hdfs://` roots and a cluster master aren't
supported: the course HDFS playground would need the container on its network, HDFS input/output and
workers with Python 3.11 (its workers run 3.8).

## 7. Limitations and Future Work

**Current limitations:**

- **One language.** Only Yopowi is loaded and tested. The schema and pipeline take a language code
  everywhere, but there is no language picker and no second language has been run.
- **Small, reused test set.** 25 gold sentences, one model (gpt-oss-20b), and the system was tuned on the
  same 25 sentences, so the results are preliminary.
- **Yopowi → English is preliminary.** Words are matched by spelling with a crude stem finder; the model
  works out affixes from the grammar rules. A real affix parser and the round-trip evaluation (SCRUM-112)
  were not finished.
- **Quality depends on the dictionary and grammar.** A word or rule the sources lack can't be translated;
  vector search recovers few synonyms (recall@1 0.20).
- **Speed and hardware.** A local 20B model takes 2–5 s per sentence on a 48 GB Mac and needs about 13 GB of
  memory. Repeatable output needs the model server at parallel = 1.
- **Usability.** The page shows a lot of evidence and was built for testing and the showcase; it needs work
  for everyday learners.
- **Spark is a proof of concept.** Only the Spark ML classifier feeds the app; the Gold tables don't. It runs
  in local mode only (no cluster or HDFS).

**Industry panel feedback (Nov 30 showcase).** The panelists were mostly impressed. They noted:

1. **It handles only one language.** → Next: a language picker and a second language (e.g. Cherokee).
2. **The UI needs usability improvements.** → Next: a simpler default view for learners, with the evidence
   panel on request.
3. **Poster improvements**, for example a legend and scale information for the chrF++ score. → Done in this
   README: section 5 explains each metric and its range (chrF++ 0–100, word F1 0–1).

**Future work (roadmap from the poster):**

- **Evaluation:** 150+ test sentences held out from tuning, chrF++ with confidence intervals, round-trip
  evaluation.
- **GraphRAG:** a grammar-rule graph, a Wikidata concept graph and a hybrid, compared with today's text RAG.
- **Languages and models:** a language picker (e.g. Cherokee); commercial and larger models (e.g. Amazon
  Bedrock); Yopowi → English morphology.
- **Scale:** Spark on a cluster with HDFS (what it would take is in section 6.5).

## 8. Team Contributions

| Member | Main contributions |
|---|---|
| **Eric Medlock** (project lead) | Data profiling (Sprint 1); database design and ingestion review; the RAG pipeline: prompt builder, grammar rendering, router, translator, output check, translation API and web page; Yopowi → English (preliminary); grammar conventions; per-sentence rule selection; evidence panel, gold-sentence picker and Results page; Spark service, Bronze layer and runner; language auto-detect integration; Docker Compose deployment; chrF++ and word-order metrics; evaluation runs; Playwright browser tests and fresh-install test; README, ARCHITECTURE.md and diagrams; sprint reports and poster; reviews and merges |
| **Ryan Brown** | English lemmatizer (spaCy); dictionary and grammar ingestion; sense embeddings, vector lookup and top-k retrieval; Spark Silver layer (cleaning, deduplication, joins for 5 tables); system evaluation: per-stage timings, latency benchmark, 10× retrieval test, failure cases |
| **Justin Maccreery** | Environment setup and testing; gold-set checking; evaluation harness (`run_eval`); full-context baseline file; Spark Gold layer and Spark SQL queries; system diagrams; full-context mode and the full-context vs. RAG benchmark |
| **Alec Pike** | Linguist: created and validated the Yopowi language data and supplement vocabulary; out-of-vocabulary fallback strategy; grammar and gloss consultation; gold-set review; first Spark ML model (part-of-speech classifier) and its rework; Windows fix for `db/load_db.sh` |

Per-sprint detail: the "Team Contributions" section of each report in [docs/sprints/](docs/sprints/).

## 9. Using the app

- **Direction:** the toggle sets English → Yopowi or Yopowi → English. Yopowi → English is
  preliminary: words are matched by spelling, and the model works out prefixes and suffixes from
  the grammar rules (the prompt includes an analysis of each affixed word: prefix + stem + suffix).
- **Auto-detect:** about 0.3 s after you stop typing, the page asks the word-language model
  (Spark ML, section 6.5) which language the text is in, shows "Detected: English (n of m words)" and
  sets the toggle. You can still click the toggle.
- **Direction guard:** if you submit text that looks like the other language than the toggle says,
  the page warns and waits; **Translate anyway** sends it as is.
- **Example buttons:** fill the box and set the direction (no automatic translate). These sentences
  are not in the prompt as examples.
- **Try a gold sentence:** picks one of the reviewed gold sentences (English or Yopowi side, by the
  toggle). After translating, **Compare with the gold reference** shows the reference and its
  word-by-word breakdown.
- **Context given to the model:** RAG (default, the retrieved words) or Full (the whole dictionary,
  about 29,000 tokens; needs a 40960-token context and is slow).
- **After a translation (the evidence panel):**
  - Summary: the translation, words retrieved, grammar rules given to the model, unknown words, time.
  - *How each English word was found* (English → Yopowi): exact match, vector match (with its
    similarity), no match, or skipped by design (function words the grammar handles).
  - *Words used*, and *Grammar rules given to the model* (collapsed; each with its source: the Vulgar
    Lang grammar or a team convention).
- **Warnings:**
  - *N unknown words* badge: words the lookup found nothing for, or the model flagged.
  - *Not found by the lookup*: no dictionary or vector match; the model writes `[UNK:word]`.
  - *Flagged by the model as unknown*: the model said it had no word for it.
  - *Not among the dictionary words retrieved* (unverified): an output word that isn't a retrieved word
    or a grammar form. It may still be right; check it.
  - *Matched in the dictionary but not used* (missing): a retrieved English word left out.
- **Time:** `latency_ms` is the whole request on the server. `timings_ms` (API) splits it into
  `parse`, `rules` (grammar-rule selection), `retrieval` (dictionary and vector lookup, word analysis),
  `prompt`, `llm` (the model call, usually over 95%) and `check` (the output check); they add up to
  the latency within a few ms.
- **Input:** up to 500 characters (the box stops there; the API rejects more with 422). Text with no
  letters or digits shows "Nothing to translate: enter some words."

### 9.1 Results page

<http://localhost:8000/results> (the **Results** link at the top of the translator) shows the evaluation
results: the official numbers per direction, RAG vs. the whole dictionary (SCRUM-127), rule selection
(SCRUM-136), parallel 1 vs. 4 repeatability, where the time goes (SCRUM-117), the UI and robustness tests,
and a per-sentence explorer. It reads only committed files in `evaluation/results/` (in Docker that folder
is mounted read-only into the app container) and never calls the model, so it works with the LLM off.
Every card names its source files and their dates; a card whose file is missing says "Not available".

The page reads `evaluation/results/results_summary.json` (also at `GET /api/results`). After a result
file it uses changes, regenerate it (a unit test fails while it is out of date):

```bash
python -m evaluation.build_results_summary
```

## 10. Running the tests and evaluations

**Unit tests** (host, Python 3.14):

```bash
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m spacy download en_core_web_sm
pytest
```

DB tests need `RAEJ_TEST_DSN` (a throwaway database; see `.env.example`); live tests need
`RAEJ_LIVE_LMSTUDIO=1` / `RAEJ_LIVE_DB=1`. Without them they are skipped.

**Browser tests of the web UI** (Playwright + Chromium, `tests/e2e/`; skipped by plain `pytest`).
With the app running and the model loaded:

```bash
pip install -r requirements-e2e.txt
python -m playwright install chromium
pytest -m e2e tests/e2e                                          # both tiers, about 2 minutes
pytest -m "e2e and not live" tests/e2e                           # deterministic tier: faked LLM, no model needed
pytest -m "e2e and live" tests/e2e                               # live tier: the real LLM
RAEJ_DEMO_RUNS=3 pytest -m "e2e and live" tests/e2e/test_demo_path.py      # the demo path, 3 times in a row
RAEJ_E2E_BASE_URL=http://localhost:8001 pytest -m e2e tests/e2e/test_ui.py   # another app URL
```

Every browser test fails on a console error or a 4xx/5xx response unless it fakes one on purpose.
`tests/e2e/test_visual.py` compares screenshots with baselines in `tests/e2e/visual_baselines/`. They are
machine-specific (made on the Mac in `meta.json`; the test skips on other machines). After a deliberate UI
change, rewrite them with `RAEJ_UPDATE_VISUAL=1 pytest -m e2e tests/e2e/test_visual.py`.

They fail on what must work (a translation and its panels appear, no error, the direction guard,
error messages, the same output three times in one session, the Results page) and only record the exact
model text, which can drift after a model reload. Output goes to `evaluation/results/sprint5/ui_tests/`
(git-ignored): screenshots and `ui_test_report_latest.md`. Two opt-in settings change committed files:

- `RAEJ_UPDATE_REPORT=1` writes the committed `ui_test_report.md` (the Results page's test card reads it;
  then run `python -m evaluation.build_results_summary`).
- `RAEJ_RECORD_DEMO=1` re-records `demo_backup.webm` / `.mp4`, the 60-second happy-path recording
  (`RAEJ_RECORD_DEMO=1 pytest -m e2e tests/e2e/test_demo_video.py`). Without it the video test is skipped.

**Gold evaluation** (load the model with parallel = 1 first, section 6.2):

```bash
python -m evaluation.run_eval --prompts v1 --runs 3
python -m evaluation.run_eval --modes full,rag --prompts v1 --runs 3   # vs. the full-context baseline (40960 context)
```

Results go to `evaluation/results/` (`<tag>.md`, `.csv`, `.json`, charts). Every call writes a
`fact_translation` row.

**System evaluation** (performance and robustness of the running stack, `evaluation/system_eval.py`):

```bash
python -m evaluation.system_eval perf --base-url http://localhost:8000      # the gold sentences over HTTP: latency, per-stage timings
python -m evaluation.system_eval robustness --base-url http://localhost:8000 # empty, 2,000-character and unknown-word inputs
```

`scale` (retrieval time at 10x the dictionary, in a throwaway copy of the database) needs the app
stopped first; the steps and the manual failure cases (`--case llm_down | wrong_key | postgres_down`)
are in the script's docstring. Results: `evaluation/results/sprint5/system_eval.json` (add
`--out <file>` to write elsewhere).

## 11. Troubleshooting

| Symptom | Fix |
|---|---|
| Translation shows "LLM unavailable", or `/health` has `"llm": false` | The app container can't reach the LLM server. Check `ollama list` (or LM Studio's server) works on the host. Linux + Ollama: `OLLAMA_HOST=0.0.0.0`, restart Ollama. LM Studio, or an LLM on another machine: set `DOCKER_LLM_BASE_URL` / `DOCKER_EMBED_BASE_URL` in `.env` (section 6.3 step 2), then `docker compose up -d`. |
| "LLM server unreachable" although the server is up | A wrong `LLM_API_KEY` gives the same message as a server that is down. Check the key. |
| `/health` says `"status": "ok"` but translation fails with a model error | `/health` only checks that the LLM server answers. Check its `model` value: `<MODEL ID HERE>` means `LLM_MODEL` is still the `.env.example` placeholder (section 6.3 step 2), then `docker compose up -d`. |
| "Configuration error: ... LLM_MODEL ..." | `LLM_MODEL` missing in `.env`: set it, then `docker compose up -d`. |
| Translations cut off, empty, nonsense, or an error after a long wait | Context too small: Ollama `OLLAMA_CONTEXT_LENGTH=8192` (restart Ollama; `ollama ps` shows it); LM Studio `lms load ... -c 40960`. |
| The page shows "Translating…" for a long time | The page has no timeout of its own: if the LLM hangs, it waits up to the server's 120 s timeout (`LLM_TIMEOUT_SECONDS`), then shows the error. Full mode: set `LLM_TIMEOUT_SECONDS=300`. |
| The same sentence gives different translations from run to run (even at temperature 0 with a seed), or the first call after a reload differs | The model runs with parallel > 1. LM Studio: `lms load openai/gpt-oss-20b -c 40960 --parallel 1`, check `lms ps` (a restarted engine can come back with parallel 4). A warm-up request doesn't help. Ollama (untested): `OLLAMA_NUM_PARALLEL=1` before `ollama serve`. |
| `db/load_db.sh` ends with `grammar_rule 68` (not 72), or `--check` doesn't say `conventions: all 4 up to date`; outputs ignore the possessive, future and question conventions | The team conventions aren't loaded (the seed predates them): run `db/load_db.sh`. (`--check`'s "68 grammar rules" line counts the grammar source only; the page shows only the rules given for one sentence, e.g. 11.) |
| `db/load_db.sh` warns "embedding skipped" | The embedding server isn't reachable: start Ollama and `ollama pull nomic-embed-text` (or load the embedding model in LM Studio), then run `db/load_db.sh` again. Translation works meanwhile, with exact matches only. |
| English words with no exact dictionary match are listed as unknown | No vectors for this embedding model, or the wrong `SIMILARITY_THRESHOLD` (0.68 Ollama, 0.69 LM Studio). `db/load_db.sh --check` shows `N of N senses` for your model. |
| `/health` has `"postgres": false`, or `db/load_db.sh` "cannot connect to Postgres" | Postgres isn't running or `POSTGRES_*` in `.env` is wrong: `docker compose ps`, `docker compose up -d`. If you moved Postgres to another port, `POSTGRES_PORT` in `.env` must match. |
| `docker compose up` says port 5432 or 8000 is already allocated | Another Postgres or app is using it. Stop it, or change the left-hand port in `docker-compose.yml` (and `POSTGRES_PORT` in `.env` for Postgres); section 6.3 step 2. |
| `docker compose up` says the container name "/postgres" or "/python-app" is already in use | Another container has that name (e.g. your own Postgres). Stop or rename it, or change `container_name` in `docker-compose.yml` (for `postgres`, also the two `docker inspect ... postgres` calls in `setup.sh`). |
| `env file … .env not found` | `cp .env.example .env` (section 6.3 step 2). |
| App container keeps restarting with "Can't find model 'en_core_web_sm'" | Old image: `docker compose up -d --build`. |
| "Nothing to translate: enter some words." | The text has no letters or digits (e.g. `?!...`). |
| The text box stops at 500 characters; the API returns 422 for longer text | The limit is 500 characters per request; translate one sentence at a time. |
| No "Detected: …" line on the page | `app/services/word_language_yopowi.json` is missing (run the Spark pipeline, section 6.5) or the app isn't running (`docker compose ps`). |
| Spark: Java 17 or another pyspark version, or `JAVA_GATEWAY_EXITED` | Old image: `docker compose --profile pipeline build spark`. |
| Spark: `--layers model` or `sql_queries` says Gold/Silver output is missing | Run the full pipeline first (section 6.5). |
| Linux: files in `data/spark/` owned by another user | Add `UID`/`GID` to `.env` (section 6.5), then `sudo chown -R $(id -u):$(id -g) data/spark evaluation/results/sprint4 app/services`. |
| Host `pytest`: `Can't find model 'en_core_web_sm'` | `python -m spacy download en_core_web_sm`. |
| Windows: `Activate.ps1 cannot be loaded … running scripts is disabled` | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, then activate the venv again (`.venv\Scripts\Activate.ps1`). |
| `Found orphan containers …` warning | Harmless (left over from an older compose file). |

## 12. Repository layout and links

| Path | What |
|---|---|
| `app/api/`, `app/web/` | FastAPI: the JSON API (`/api/translate`, `/api/detect-language`, `/api/gold-sentences`, `/api/results`) and the web pages (`/`, `/results`, `/lookup`, `/health`) |
| `app/controller/` | The translation pipeline: router (direction, retrieval, rule selection), parsers, translator, output check |
| `app/prompting/`, `app/llm/` | Prompt building; the one OpenAI-compatible LLM client (LM Studio, Ollama, OpenAI) |
| `app/services/` | Database access (dictionary, grammar, vectors, analytics), language detection |
| `app/ingestion/` | Loaders for the dictionary, grammar, conventions and embeddings (used by `db/load_db.sh`) |
| `app/pipeline/` | Spark Bronze/Silver/Gold, Spark SQL, Spark ML |
| `db/` | Schema, the seed dump, `load_db.sh` |
| `data/conlang/` | Yopowi source files: dictionary, grammar (`Yopowi.vulgar`), team conventions |
| `data/gold_set.json` | The 25 reviewed gold sentences |
| `evaluation/` | Evaluation scripts; results in `evaluation/results/` |
| `tests/`, `tests/e2e/` | Unit tests; Playwright UI tests |
| `docker-compose.yml`, `app/Dockerfile`, `app/Dockerfile.spark` | The stack: `postgres`, `python-app`, `spark` (profile `pipeline`) |
| `setup.sh` | Starts the stack, loads the seed if needed and checks the endpoints (no LLM, no conventions or vectors: run `db/load_db.sh` after it) |
| `docs/` | Architecture diagram (`architecture_sprint4.*`, and the original `architecture_proposal.pdf`), database schema (`database_schema.md`), search and fallback design |
| `docs/sprints/` | The team's sprint reports (Sprints 1, 3, 4, 5) |
| `presentation/` | Showcase poster (PDF), CIO preview slides and executive summary |
| `project_docs/` | Course assignment sheets and report templates; Sprint 2 notes and Sprint 3 screenshots |

- **Repository:** <https://github.com/ericmedlock/itcs4160-5160-RAEJ> (private; the instructor,
  `qcheng1-prog`, has collaborator access). Default branch `main`; Jira project RAEJ (`SCRUM-<n>`).
- **Team:** see section 8.
- **Demo video:** [evaluation/results/sprint5/ui_tests/demo_backup.mp4](evaluation/results/sprint5/ui_tests/demo_backup.mp4)
  (64 s, recorded by the browser tests).
- **Design:** [ARCHITECTURE.md](ARCHITECTURE.md), [docs/architecture_sprint4.png](docs/architecture_sprint4.png),
  [docs/database_schema.md](docs/database_schema.md),
  [docs/SearchPipelineAndFallbackStrategies.md](docs/SearchPipelineAndFallbackStrategies.md).
- **Results:** official translation numbers in `evaluation/results/official_*.json`; system evaluation
  [evaluation/results/sprint5/system_eval.md](evaluation/results/sprint5/system_eval.md); UI tests
  [evaluation/results/sprint5/ui_tests/ui_test_report.md](evaluation/results/sprint5/ui_tests/ui_test_report.md);
  Spark [evaluation/results/sprint4/](evaluation/results/sprint4/).
