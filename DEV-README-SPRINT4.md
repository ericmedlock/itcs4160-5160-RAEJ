# RAEJ: Sprint 4 developer setup (Spark pipeline)

Instructor guide (full run: pipeline, Spark SQL, ML model, live detection in the app): [README-SPRINT4.md](README-SPRINT4.md).

Follow the steps in order, from the repo root. About 10 minutes.

## 1. Requirements

- Docker: Docker Desktop on Windows/macOS, Docker Engine + the Compose plugin on Linux.
- Git.

Nothing else on your computer for Spark: Java 11 (Temurin), Spark 3.5.0 and
PySpark are installed inside the `spark` image.

## 2. Get the code

```bash
git fetch && git checkout main && git pull
```

## 3. Settings

No `.env` yet:

```bash
cp .env.example .env
```

Already have one: copy the `# --- Spark pipeline ...` block from the end of
`.env.example` into it (all commented out, so the defaults apply).

Linux only, if `id -u` isn't 1000:

```bash
echo "UID=$(id -u)" >> .env && echo "GID=$(id -g)" >> .env
```

## 4. Build the Spark image (installs Java, Spark and PySpark)

```bash
docker compose --profile pipeline build spark
```

## 5. Check it

```bash
docker compose --profile pipeline run --rm spark java -version
docker compose --profile pipeline run --rm spark python -c "import pyspark; print(pyspark.__version__)"
```

Expected: `openjdk version "11.…"` (Temurin) and `3.5.0`.

## 6. Update your host Python venv

This is the app's Python 3.14 environment, for the app and the normal `pytest`.
`requirements-spark.txt` is **not** installed here; the spark image installs it.

```bash
python3.14 -m venv .venv          # only if .venv doesn't exist (Windows: py -3.14 -m venv .venv)
source .venv/bin/activate         # macOS/Linux
.venv\Scripts\Activate.ps1        # Windows PowerShell
pip install -r requirements.txt
python -m spacy download en_core_web_sm
```

## 7. Run Bronze (loads the data)

```bash
docker compose --profile pipeline run --rm spark python -m app.pipeline run --lang-code yopowi --layers bronze
```

Expected:

```text
layer   dataset       rows
------  ------------  ----
bronze  dictionary    3015
bronze  supplement      22
bronze  vulgar_lines  3000
bronze  conventions      4
```

Output: Parquet + `manifest.json` in `data/spark/bronze/yopowi/` (git-ignored),
counts in `evaluation/results/sprint4/record_counts.json`. Re-running is safe.

## 8. Run the tests

```bash
docker compose --profile pipeline run --rm spark pytest -m spark
pytest
```

Expected: `24 passed, 1 deselected` in the container. The host `pytest` (venv active) passes
and skips the Spark tests.

## 9. Pointing at your own Spark / storage

Set in `.env` (or for one run: `docker compose ... run --rm -e NAME=value spark ...`).
Only the defaults are tested.

- `SPARK_MASTER`: default `local[*]`. A `spark://host:7077` master needs workers with Python 3.11 and `requirements-spark.txt`.
- `SPARK_INPUT_ROOT`: source files, default `data/conlang`.
- `SPARK_OUTPUT_ROOT`: where `bronze/`, `silver/`, `gold/` go, default `data/spark`. Relative to the repo root; `hdfs://` isn't supported yet.

## 10. Troubleshooting

| Problem | Fix |
| --- | --- |
| `docker compose up` (the app): `env file … .env not found` | Do step 3 (`cp .env.example .env`) |
| Step 5 shows Java 17 or pyspark 3.5.9, or `JAVA_GATEWAY_EXITED` | Old image: run step 4 again |
| Host `pytest`: `Can't find model 'en_core_web_sm'` | `python -m spacy download en_core_web_sm` (step 6) |
| Windows: `Activate.ps1 cannot be loaded … running scripts is disabled` | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, then activate again |
| Linux: files in `data/spark/` owned by another user | Step 3 (UID/GID), then `sudo chown -R $(id -u):$(id -g) data/spark evaluation/results/sprint4` |
| `Found orphan containers …` warning | Harmless (left over from an older compose file) |

## 11. Running on the course Spark cluster (not supported yet)

The course HDFS playground (Spark `spark://spark-master:7077`, HDFS `hdfs://hadoop-namenode:9000`) would need:

- the `spark` container on the playground's network, `ai-data-network`;
- `SPARK_MASTER=spark://spark-master:7077` plus a driver host the workers can reach (`spark.driver.host`);
- input and output in HDFS (`hdfs dfs -put` the sources; `hdfs://` roots, which the pipeline rejects today);
- `manifest.json` and `record_counts.json` written through HDFS instead of local files;
- workers with Python 3.11: the playground's run Python 3.8, which the shared app modules don't support.
