# RAEJ

## 1. What RAEJ is

RAEJ translates between English and a constructed language (Yopowi) using only a dictionary and a
grammar reference, with no parallel corpus. For each sentence it looks up the dictionary words and
grammar rules it needs in PostgreSQL (pgvector for meaning-based matches) and gives only that context
to a local LLM (retrieval-augmented generation, RAG). Both directions work: English → Yopowi, and
Yopowi → English (preliminary). A Spark pipeline prepares the data and trains the model that detects
which language you typed.

Architecture: [docs/architecture_sprint4.png](docs/architecture_sprint4.png). Code layout, data model
and runtime flow: [ARCHITECTURE.md](ARCHITECTURE.md).

Contents: [2 Requirements](#2-requirements) · [3 Tested models](#3-tested-models) ·
[4 Full rebuild from scratch](#4-full-rebuild-from-scratch) · [5 Rebuild an existing install](#5-rebuild-an-existing-install) ·
[6 Using the app](#6-using-the-app) · [7 Running the tests and evaluations](#7-running-the-tests-and-evaluations) ·
[8 Optional: Spark pipeline](#8-optional-spark-pipeline) · [9 Troubleshooting](#9-troubleshooting) ·
[10 Repository, team and links](#10-repository-team-and-links)

## 2. Requirements

- **Docker** with Docker Compose (Docker Desktop on macOS/Windows; Docker Engine + the Compose plugin on Linux).
- **An LLM server on the same machine:** [Ollama](https://ollama.com) or [LM Studio](https://lmstudio.ai).
- **Python 3.10 or newer** on the host, for `db/load_db.sh` (it makes its own small virtualenv). The
  host test suite needs Python 3.14.
- **Git** and `curl`.
- **Memory and disk:** gpt-oss-20b needs about 13 GB of RAM (or unified/GPU memory) while loaded; plan
  for 16 GB free. Disk: about 13 GB for the model, 2 GB for the app and Postgres images, 1.3 GB more
  for the optional Spark image.
- **Tested on** macOS (Apple Silicon, 48 GB). Linux: Ollama must listen on all addresses (section 4 step 3).
  Windows: the Docker steps are the same; not tested end to end by us.

Ports: the app on **8000**, Postgres on **5432** (both changeable, step 2 of section 4).

## 3. Tested models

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

**Official results** (2026-11-22, LM Studio gpt-oss-20b, parallel = 1 checked before and after the runs,
the 25 reviewed gold sentences): [evaluation/results/official_en.json](evaluation/results/official_en.json)
and [official_reverse.json](evaluation/results/official_reverse.json).

| Direction | Word F1 | chrF++ | Exact | Same words, other order | Sentences with [UNK] |
|---|---|---|---|---|---|
| English → Yopowi | 0.821 | 67.5 | 3 | 2 | 2 |
| Yopowi → English | 0.758 | 67.0 | 3 | 0 | 0 |

They supersede `final2_*.json` and `det_p1_*.json`, which ran before an unexplained LM Studio output
shift on 2026-11-22. Ollama gives different exact outputs from LM Studio for the same prompts.

## 4. Full rebuild from scratch

Run every command from the repo root. Shown for Ollama, with the LM Studio alternative where it differs.

### 1. Clone

The repository is private; you need collaborator access.

```bash
git clone https://github.com/ericmedlock/itcs4160-5160-RAEJ.git
cd itcs4160-5160-RAEJ
```

### 2. Settings (`.env`)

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

Keep the `POSTGRES_*` lines. `POSTGRES_HOST` is unset in `.env.example`: host-run
app/scripts default to `localhost`, while the Compose app defaults to the `postgres`
service. Set `POSTGRES_HOST` in `.env` to use another database host. `.env` is
git-ignored; never commit it.

**If port 8000 or 5432 is already in use:** change the left-hand port in `docker-compose.yml`
(e.g. `"5433:5432"` or `"8001:8000"`). For a new Postgres port also set `POSTGRES_PORT=5433` in `.env`:
`db/load_db.sh` runs on the host and connects through it (otherwise it loads whatever Postgres is on
5432). For a new app port, open `http://localhost:<port>/` instead of 8000 below.

### 3. Get the models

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

### 4. Build and start the app and the database

```bash
docker compose up -d --build
docker compose ps                 # postgres "healthy", python-app "Up"
```

The first build takes a few minutes (it installs the English parser model). A new database volume
loads `db/raej_demo_seed.sql` (schema, dictionary, grammar) automatically.

### 5. Load the rest of the data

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

### 6. Open the app

- <http://localhost:8000/> is the translator.
- <http://localhost:8000/health> must show `"postgres": true`, `"llm": true` and your model name.
  (`"llm": true` only means the LLM server answers; it also shows for the `.env.example` placeholder
  model, so check the `model` value.)
- <http://localhost:8000/docs> is the API, <http://localhost:8000/lookup> a single-word lookup (no LLM).

### 7. Try it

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

## 5. Rebuild an existing install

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

## 6. Using the app

- **Direction:** the toggle sets English → Yopowi or Yopowi → English. Yopowi → English is
  preliminary: words are matched by spelling, and the model works out prefixes and suffixes from
  the grammar rules (the prompt includes an analysis of each affixed word: prefix + stem + suffix).
- **Auto-detect:** about 0.3 s after you stop typing, the page asks the word-language model
  (Spark ML, section 8) which language the text is in, shows "Detected: English (n of m words)" and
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

### Results page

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

## 7. Running the tests and evaluations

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

**Gold evaluation** (load the model with parallel = 1 first, section 3):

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

## 8. Optional: Spark pipeline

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

## 9. Troubleshooting

| Symptom | Fix |
|---|---|
| Translation shows "LLM unavailable", or `/health` has `"llm": false` | The app container can't reach the LLM server. Check `ollama list` (or LM Studio's server) works on the host. Linux + Ollama: `OLLAMA_HOST=0.0.0.0`, restart Ollama. LM Studio, or an LLM on another machine: set `DOCKER_LLM_BASE_URL` / `DOCKER_EMBED_BASE_URL` in `.env` (section 4 step 2), then `docker compose up -d`. |
| "LLM server unreachable" although the server is up | A wrong `LLM_API_KEY` gives the same message as a server that is down. Check the key. |
| `/health` says `"status": "ok"` but translation fails with a model error | `/health` only checks that the LLM server answers. Check its `model` value: `<MODEL ID HERE>` means `LLM_MODEL` is still the `.env.example` placeholder (section 4 step 2), then `docker compose up -d`. |
| "Configuration error: ... LLM_MODEL ..." | `LLM_MODEL` missing in `.env`: set it, then `docker compose up -d`. |
| Translations cut off, empty, nonsense, or an error after a long wait | Context too small: Ollama `OLLAMA_CONTEXT_LENGTH=8192` (restart Ollama; `ollama ps` shows it); LM Studio `lms load ... -c 40960`. |
| The page shows "Translating…" for a long time | The page has no timeout of its own: if the LLM hangs, it waits up to the server's 120 s timeout (`LLM_TIMEOUT_SECONDS`), then shows the error. Full mode: set `LLM_TIMEOUT_SECONDS=300`. |
| The same sentence gives different translations from run to run (even at temperature 0 with a seed), or the first call after a reload differs | The model runs with parallel > 1. LM Studio: `lms load openai/gpt-oss-20b -c 40960 --parallel 1`, check `lms ps` (a restarted engine can come back with parallel 4). A warm-up request doesn't help. Ollama (untested): `OLLAMA_NUM_PARALLEL=1` before `ollama serve`. |
| `db/load_db.sh` ends with `grammar_rule 68` (not 72), or `--check` doesn't say `conventions: all 4 up to date`; outputs ignore the possessive, future and question conventions | The team conventions aren't loaded (the seed predates them): run `db/load_db.sh`. (`--check`'s "68 grammar rules" line counts the grammar source only; the page shows only the rules given for one sentence, e.g. 11.) |
| `db/load_db.sh` warns "embedding skipped" | The embedding server isn't reachable: start Ollama and `ollama pull nomic-embed-text` (or load the embedding model in LM Studio), then run `db/load_db.sh` again. Translation works meanwhile, with exact matches only. |
| English words with no exact dictionary match are listed as unknown | No vectors for this embedding model, or the wrong `SIMILARITY_THRESHOLD` (0.68 Ollama, 0.69 LM Studio). `db/load_db.sh --check` shows `N of N senses` for your model. |
| `/health` has `"postgres": false`, or `db/load_db.sh` "cannot connect to Postgres" | Postgres isn't running or `POSTGRES_*` in `.env` is wrong: `docker compose ps`, `docker compose up -d`. If you moved Postgres to another port, `POSTGRES_PORT` in `.env` must match. |
| `docker compose up` says port 5432 or 8000 is already allocated | Another Postgres or app is using it. Stop it, or change the left-hand port in `docker-compose.yml` (and `POSTGRES_PORT` in `.env` for Postgres); section 4 step 2. |
| `docker compose up` says the container name "/postgres" or "/python-app" is already in use | Another container has that name (e.g. your own Postgres). Stop or rename it, or change `container_name` in `docker-compose.yml` (for `postgres`, also the two `docker inspect ... postgres` calls in `setup.sh`). |
| `env file … .env not found` | `cp .env.example .env` (section 4 step 2). |
| App container keeps restarting with "Can't find model 'en_core_web_sm'" | Old image: `docker compose up -d --build`. |
| "Nothing to translate: enter some words." | The text has no letters or digits (e.g. `?!...`). |
| The text box stops at 500 characters; the API returns 422 for longer text | The limit is 500 characters per request; translate one sentence at a time. |
| No "Detected: …" line on the page | `app/services/word_language_yopowi.json` is missing (run the Spark pipeline, section 8) or the app isn't running (`docker compose ps`). |
| Spark: Java 17 or another pyspark version, or `JAVA_GATEWAY_EXITED` | Old image: `docker compose --profile pipeline build spark`. |
| Spark: `--layers model` or `sql_queries` says Gold/Silver output is missing | Run the full pipeline first (section 8). |
| Linux: files in `data/spark/` owned by another user | Add `UID`/`GID` to `.env` (section 8), then `sudo chown -R $(id -u):$(id -g) data/spark evaluation/results/sprint4 app/services`. |
| Host `pytest`: `Can't find model 'en_core_web_sm'` | `python -m spacy download en_core_web_sm`. |
| Windows: `Activate.ps1 cannot be loaded … running scripts is disabled` | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, then activate the venv again (`.venv\Scripts\Activate.ps1`). |
| `Found orphan containers …` warning | Harmless (left over from an older compose file). |

## 10. Repository, team and links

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
| `project_docs/` | The submitted sprint reports |

- **Repository:** <https://github.com/ericmedlock/itcs4160-5160-RAEJ> (private; the instructor,
  `qcheng1-prog`, has collaborator access). Default branch `main`; Jira project RAEJ (`SCRUM-<n>`).
- **Team:** Ryan Brown, Alec Pike, Eric Medlock, Justin Maccreery.
- **Design:** [ARCHITECTURE.md](ARCHITECTURE.md), [docs/architecture_sprint4.png](docs/architecture_sprint4.png),
  [docs/SearchPipelineAndFallbackStrategies.md](docs/SearchPipelineAndFallbackStrategies.md).
- **Results:** official translation numbers in `evaluation/results/official_*.json`; system evaluation
  [evaluation/results/sprint5/system_eval.md](evaluation/results/sprint5/system_eval.md); UI tests
  [evaluation/results/sprint5/ui_tests/ui_test_report.md](evaluation/results/sprint5/ui_tests/ui_test_report.md);
  Spark [evaluation/results/sprint4/](evaluation/results/sprint4/).
