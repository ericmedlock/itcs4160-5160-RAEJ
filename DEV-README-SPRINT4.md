# RAEJ: Sprint 4 developer setup (Spark pipeline)

How to get the Spark pipeline running on your machine and build the Bronze
layer. Run the steps in order. Every command runs from the repo root.

You do **not** install Java or Spark on your computer. Both live inside the
`spark` Docker container. The same commands work on Windows (PowerShell),
macOS and Linux, on Intel/AMD and ARM (Apple Silicon) machines.

| In the container | Version | Why |
| --- | --- | --- |
| Java | **11, Eclipse Temurin** | Same as the course HDFS playground's Spark nodes (`apache/spark:3.5.0`) |
| Spark (PySpark) | **3.5.0** | Same as the course HDFS playground |
| Python | **3.11** | The shared app modules (`app.models.schemas`, …) need 3.10+; the playground's Python 3.8 can't import them |

Spark runs in local mode (`local[*]`) inside the container. No cluster is
needed; see sections 10 and 11 to point it elsewhere.

## 1. Requirements

- Docker Desktop (Windows, macOS) or Docker Engine with the Compose plugin (Linux).
  Check: `docker compose version`
- Git

## 2. Get the code

```bash
git checkout main
git pull
```

Until SCRUM-107 is merged, use its branch instead: `git checkout SCRUM-107-spark-bronze`.

## 3. Create `.env` (and, on Linux, set your user id)

`docker compose` needs a `.env` file in the repo root, even for the spark
service. If you don't have one yet:

```bash
cp .env.example .env
```

The Spark settings in it are commented out, so the defaults apply (see
section 10).

**Linux only** (skip this on Windows and macOS): the container writes files as
user `1000:1000`. If `id -u` prints something other than 1000, add your ids:

```bash
echo "UID=$(id -u)" >> .env
echo "GID=$(id -g)" >> .env
```

Without this, files in `data/spark/` will belong to another user.

## 4. Build the Spark image (installs Java 11 Temurin, Spark 3.5.0, Python 3.11)

```bash
docker compose --profile pipeline build spark
```

The image is about 1.25 GB; the first build takes a few minutes. Run it again
whenever `app/Dockerfile.spark` or `requirements-spark.txt` changes after a pull.
Changes to Python code under `app/` need no rebuild: the repo is mounted into
the container.

## 5. Check Java and Spark

```bash
docker compose --profile pipeline run --rm spark java -version
docker compose --profile pipeline run --rm spark python -c "import pyspark; print(pyspark.__version__)"
docker compose --profile pipeline run --rm spark python --version
```

Expected: `openjdk version "11.…"` with `Temurin` on the next line, `3.5.0`, and `Python 3.11.…`.

## 6. Run the Bronze pipeline

```bash
docker compose --profile pipeline run --rm spark python -m app.pipeline run --lang-code yopowi --layers bronze
```

Expected table:

```text
layer   dataset       rows
------  ------------  ----
bronze  dictionary    3015
bronze  supplement      22
bronze  vulgar_lines  3000
bronze  conventions      4
```

Leave out `--layers bronze` to run all four layers (bronze, silver, gold,
model). Silver, Gold and model are still empty stubs (SCRUM-109, SCRUM-110,
SCRUM-134), so they show `(none)`.

Re-running is safe. Each run overwrites the previous output with the same result.

## 7. Where the output goes

| Path | Contents |
| --- | --- |
| `data/spark/bronze/yopowi/<dataset>/` | Parquet, one folder per dataset |
| `data/spark/bronze/yopowi/manifest.json` | Per source: file name, file size, rows, load seconds |
| `evaluation/results/sprint4/record_counts.json` | Rows per layer and dataset for the last run |

These are the default paths; `SPARK_OUTPUT_ROOT` moves the `data/spark/`
part (section 10). `data/spark/` is git-ignored. It is not shared through git, so everyone runs
step 6 on their own machine. Run it again after pulling changes to
`data/conlang/` or `app/pipeline/`.

## 8. Run the pipeline tests

```bash
docker compose --profile pipeline run --rm spark pytest -m spark
```

Expected: `8 passed`. On your own machine (outside Docker), plain `pytest`
skips these tests because PySpark and Java aren't installed there. That's
expected.

## 9. Troubleshooting

| Problem | Fix |
| --- | --- |
| `docker compose up` doesn't start spark | Expected: the spark service is only for one-off `run` commands (profile `pipeline`) |
| `JAVA_GATEWAY_EXITED`, `java: not found`, or step 5 shows Java 17 / pyspark 3.5.9 | The image is out of date (an early SCRUM-107 build used Java 17): run step 4 again. Expected: Java 11 Temurin, Spark 3.5.0, Python 3.11 |
| `Found orphan containers …` warning | Harmless: containers left over from an older compose file. `docker compose down --remove-orphans` clears them (it also stops postgres and the app) |
| Linux: `Permission denied` writing `data/spark/`, or files owned by another user | Do step 3, then `sudo chown -R $(id -u):$(id -g) data/spark evaluation/results/sprint4` once |
| `Cannot connect to the Docker daemon` | Start Docker Desktop (or `sudo systemctl start docker` on Linux) |

## 10. Pointing at your own Spark / storage

Three settings, read from `.env` (the spark service loads it) or set for one
run with `-e`. Leave them unset to get the defaults; only the defaults are tested.

| Setting | Default | What it does |
| --- | --- | --- |
| `SPARK_MASTER` | `local[*]` | Spark master URL. A `spark://host:7077` master needs workers with Python 3.11 and the packages in `requirements-spark.txt`, and our container must be on the cluster's network (section 11) |
| `SPARK_INPUT_ROOT` | `data/conlang` | Folder with the source files (`YopowiDictionary.csv`, …) |
| `SPARK_OUTPUT_ROOT` | `data/spark` | Folder that `bronze/`, `silver/`, `gold/` go under |

- Relative paths are relative to the repo root, so the output lands on your
  computer. An absolute path is a path **inside the container** (only `/repo`,
  the repo, is shared with your computer).
- `hdfs://` and other URL roots aren't supported yet; the pipeline stops with an error.
- `evaluation/results/sprint4/record_counts.json` always goes to the same place.

Example: write one run's output to another folder without touching `.env`:

```bash
docker compose --profile pipeline run --rm -e SPARK_OUTPUT_ROOT=data/spark_try spark python -m app.pipeline run --lang-code yopowi --layers bronze
```

`data/spark_try/` isn't git-ignored; delete it when you're done (or use a
folder under `data/spark/`).

## 11. Running on the course Spark cluster (not supported yet)

The pipeline only runs in local mode. Running it on the course HDFS
playground's cluster (Spark master `spark://spark-master:7077`, HDFS
`hdfs://hadoop-namenode:9000`) would take four changes:

1. The `spark` container joins the playground's Docker network, `ai-data-network`
   (optional, so local runs still work when the playground isn't running).
2. `SPARK_MASTER=spark://spark-master:7077` (already possible), plus a driver
   host name the workers can reach back on (Spark's `spark.driver.host`; not set
   anywhere yet).
3. HDFS input and output paths. The workers can't see this repo's files, so the
   sources must be copied into HDFS first (e.g. `hdfs dfs -put`) and
   `SPARK_INPUT_ROOT` / `SPARK_OUTPUT_ROOT` set to `hdfs://...` paths, which the
   pipeline rejects today.
4. Writing `manifest.json` and `record_counts.json` (and reading source file
   sizes) through HDFS instead of plain Python file access.

Also, the cluster's workers run Python 3.8. The driver and workers need the same
Python minor version, and the shared app modules don't support 3.8.

The instructor may need to adjust image names or URLs for her own cloud.
