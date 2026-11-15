# RAEJ: Sprint 4 setup (Spark pipeline and Spark ML)

These steps run the Sprint 4 work: a PySpark Bronze/Silver/Gold pipeline, three
Spark SQL queries and a Spark ML model, all inside a `spark` Docker container.
**Docker is the only requirement for the pipeline**: Java 11, Spark 3.5.0 and
PySpark are installed in the container image.

**To see the model in the app:** after step 8, open <http://localhost:8000/>
and type a sentence. As you type, the page uses the Spark ML model to detect
whether the text is English or Yopowi and switches the translation direction
for you (step 8).

> Course numbering: the course swapped Sprints 3 and 4. This sprint is the
> Distributed Processing assignment plus the Spark SQL and Spark ML items.
> The app (translation, database, Ollama) is set up as in
> [README-SPRINT3.md](README-SPRINT3.md); nothing there changes.

## 1. What's new in Sprint 4

- **Spark pipeline** (`app/pipeline/`), one command for all layers:
  - **Bronze:** the four source files in `data/conlang/`, loaded as raw rows.
  - **Silver:** cleaned, validated (8 checks), deduplicated and joined into 5 tables.
  - **Gold:** 3 model-ready tables (`pos_features`, `lexicon_stats`, `word_language`).
  - **Model:** a Spark ML classifier that labels a single word as Yopowi or English
    (logistic regression on character 2- and 3-grams, 80/20 train/test split).
- **Spark SQL:** 3 queries about the lexicon, saved with their output.
- **Live language detection in the app:** the model's weights are exported to
  `app/services/word_language_yopowi.json`; the web page and
  `POST /api/detect-language` use them on every request, without running Spark.
- **Record counts, query output and model metrics** are written to
  `evaluation/results/sprint4/`.

The pipeline reads the source files directly. It doesn't read from or write to
Postgres; the database is loaded exactly as in Sprint 3 (`db/load_db.sh`).

## 2. Requirements

- Docker with Docker Compose (Docker Desktop on Windows/macOS; Docker Engine +
  the Compose plugin on Linux).
- Git.
- For step 8 only (the app): your Sprint 3 setup (the app and Postgres in Docker).
  Ollama is needed for translation, but **not** for language detection.

## 3. Get the code

```bash
git fetch && git checkout sprint4 && git pull
```

## 4. Settings (`.env`)

Nothing is required: the Spark settings have working defaults. Your Sprint 3
`.env` works as it is. If you don't have one yet: `cp .env.example .env`.

Linux only, if `id -u` isn't 1000 (so the files the container writes are owned by you):

```bash
echo "UID=$(id -u)" >> .env && echo "GID=$(id -g)" >> .env
```

To point the pipeline at your own Spark or storage, see step 10.

## 5. Build the Spark image

```bash
docker compose --profile pipeline build spark
```

The first build downloads Java and Spark (a few minutes). Check it:

```bash
docker compose --profile pipeline run --rm spark java -version
docker compose --profile pipeline run --rm spark python -c "import pyspark; print(pyspark.__version__)"
```

Expected: `openjdk version "11.…"` (Temurin) and `3.5.0`.

The `spark` service has the profile `pipeline`, so a plain `docker compose up`
doesn't start it; every command below includes `--profile pipeline`.

## 6. Run the whole pipeline (loads the data, cleans it, trains the model)

```bash
docker compose --profile pipeline run --rm spark python -m app.pipeline run --lang-code yopowi
```

This runs Bronze → Silver → Gold → model in order, in about 20 seconds
(17–18 s in our tests, including container and Spark startup). It prints the
dropped-row counts from the Silver checks and then this record-count table:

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

All eight Silver checks drop 0 rows: the source data passes every check.

To run single layers, add `--layers` (comma-separated, run in pipeline order).
Each layer reads the previous layer's output, so run the earlier layers first:

```bash
docker compose --profile pipeline run --rm spark python -m app.pipeline run --lang-code yopowi --layers bronze
docker compose --profile pipeline run --rm spark python -m app.pipeline run --lang-code yopowi --layers silver,gold
docker compose --profile pipeline run --rm spark python -m app.pipeline run --lang-code yopowi --layers model
```

Re-running is safe: every layer overwrites its own output and gives the same counts.

### The ML model

The `model` layer trains and evaluates the word-language classifier on Gold
`word_language` and writes:

- `evaluation/results/sprint4/model_results.md` and `model_metrics.json`:
  train/test row counts, accuracy, weighted F1, the majority-class baseline,
  the confusion matrix, 10 sample predictions, misclassified words and limitations.
  Expected: accuracy **0.978**, weighted F1 **0.978**, baseline **0.548**.
- `app/services/word_language_yopowi.json`: the trained weights the app uses (step 8).
  The app reads this file on every request, so a retrained model takes effect
  without restarting the app.

## 7. Run the Spark SQL queries

Needs the Silver and Gold output from step 6.

```bash
docker compose --profile pipeline run --rm spark python -m app.pipeline.sql_queries --lang-code yopowi
```

It registers the Silver and Gold tables as temporary views, runs three queries
with `spark.sql(...)` and writes each query with its output to
`evaluation/results/sprint4/spark_sql.md`:

1. Which parts of speech have the most meanings per word?
2. How many English glosses map to more than one Yopowi word, and which have the most?
3. Which affixes build the most derived words?

## 8. See the model live in the app

Start (or restart) the app from your Sprint 3 setup:

```bash
docker compose up -d --build
```

Open <http://localhost:8000/> and type into the text box:

- Type an English sentence, e.g. `I will convince my brother to visit the museum with me.`
- Then a Yopowi one, e.g. `Kid mba chaand tsows kigch khist nilkh ndik kinkh.`

About 0.3 s after you stop typing, the page asks the model which language the
text is in, shows **"Detected: English (10 of 11 words)"** (or Yopowi) under
the box, and switches the **English → Yopowi / Yopowi → English** toggle to
match. Clicking the toggle yourself still works. Translating (the Translate
button) uses the LLM as in Sprint 3.

After a translation, the evidence panel shows a summary (the translation, words retrieved, grammar rules given to the model, unknown words, time), how each English word was found, the rules given to the model (collapsed), and, for a gold-set sentence, a button to compare with the gold reference.
Use the *Try a gold sentence* list to see the gold comparison.

The same detection is available as an API:

```bash
curl -s -X POST http://localhost:8000/api/detect-language \
  -H "Content-Type: application/json" \
  -d '{"text": "Kid mba chaand tsows kigch khist nilkh ndik kinkh.", "lang": "yopowi"}'
```

It returns `language` (`english` or `yopowi`), the average `p_english`, and a
label and probability for each word. The interactive API docs are at
<http://localhost:8000/docs>.

Detection runs in the app with the exported weights; Spark is only used to
train the model (step 6).

## 9. Run the tests

```bash
docker compose --profile pipeline run --rm spark pytest -m spark
```

Expected: `24 passed, 1 deselected` (about 2 minutes). They cover Bronze
counts and the manifest, Silver counts and cleaning, Gold contents and the
three SQL queries, and the model (train/test split, metrics, results files).

The app's own tests run on the host as in Sprint 3 (`pytest`); they skip the
Spark tests when pyspark isn't installed.

## 10. Pointing at your own Spark or storage

Set these in `.env` (or for one run: `docker compose --profile pipeline run --rm -e NAME=value spark ...`).
Only the defaults are tested.

| Setting | Default | Meaning |
| --- | --- | --- |
| `SPARK_MASTER` | `local[*]` | Spark master; `local[*]` uses every CPU core in the container |
| `SPARK_INPUT_ROOT` | `data/conlang` | Folder with the four source files |
| `SPARK_OUTPUT_ROOT` | `data/spark` | Where `bronze/`, `silver/` and `gold/` are written |

A `spark://host:7077` master needs workers with Python 3.11 and the packages in
`requirements-spark.txt`. `hdfs://` roots aren't supported yet.
[DEV-README-SPRINT4.md](DEV-README-SPRINT4.md) §11 lists what running on the
course HDFS playground would take.

## 11. Where everything is

| Output | Location |
| --- | --- |
| Bronze / Silver / Gold Parquet (+ Bronze `manifest.json`) | `data/spark/bronze/`, `silver/`, `gold/` (not in git) |
| Record counts per layer | `evaluation/results/sprint4/record_counts.json` |
| Spark SQL queries and output | `evaluation/results/sprint4/spark_sql.md` |
| Model metrics, confusion matrix, sample predictions | `evaluation/results/sprint4/model_results.md`, `model_metrics.json` |
| Model weights used by the app | `app/services/word_language_yopowi.json` |
| Query plans, test run, detection and translation samples | `evaluation/results/sprint4/evidence/` |
| Updated architecture diagram | `docs/architecture_sprint4.png` |
| Pipeline code | `app/pipeline/` (`bronze.py`, `silver.py`, `gold.py`, `sql_queries.py`, `model.py`) |

## 12. Troubleshooting

| Problem | Fix |
| --- | --- |
| `env file … .env not found` | `cp .env.example .env` (step 4) |
| Step 5 shows Java 17 or another pyspark version, or `JAVA_GATEWAY_EXITED` | Old image: run step 5's build again |
| `--layers model` or `sql_queries` says Gold/Silver output is missing | Run the full pipeline (step 6) first |
| No "Detected: …" line on the page | Check that `app/services/word_language_yopowi.json` exists (run step 6 if not) and that the app is running (`docker compose ps`) |
| Linux: files in `data/spark/` owned by another user | Add `UID`/`GID` to `.env` (step 4), then `sudo chown -R $(id -u):$(id -g) data/spark evaluation/results/sprint4 app/services` |
| `Found orphan containers …` warning | Harmless |
