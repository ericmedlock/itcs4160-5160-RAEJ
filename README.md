# RAEJ

Retrieval-augmented translation between **English** and a **constructed language** (Yopowi), built for ITCS 5160.
There is no parallel corpus: the system translates from a **dictionary and a grammar only**, with an LLM applying
the grammar. You choose the direction; there is no language detection.

This branch (`finished_prototype`) is a complete reference prototype. How it was built, and every problem hit on the
way, is in [`docs/prototype/BUILD_LOG.md`](docs/prototype/BUILD_LOG.md) and
[`docs/prototype/BUILD_REPORT.md`](docs/prototype/BUILD_REPORT.md). The as-built design is in
[`architecture.md`](architecture.md).

## Zero to running

### 1. Prerequisites

- **Docker Desktop** (includes Compose). Everything except the LLM server runs in containers: Postgres, Python 3.14,
  Java 21 and Spark.
- **One LLM server**, either of these (both serve an OpenAI-compatible API; the app talks to it through LangChain):

  | | LM Studio | Ollama |
  |---|---|---|
  | Chat model | `openai/gpt-oss-20b` | `gpt-oss:20b` |
  | Embedding model | `text-embedding-nomic-embed-text-v1.5` | `nomic-embed-text` |
  | Port | 1234 | 11434 |
  | Setup | load both models, start the local server | `ollama pull gpt-oss:20b` and `ollama pull nomic-embed-text` |

  gpt-oss is a reasoning model; the app sends `reasoning_effort: low` and uses only the final answer (both servers
  return the reasoning in a separate field). Embeddings are 768-dimensional, matching `vector(768)` in the schema.
  A context length of 8,192 is enough (prompts are about 600–1,000 tokens). gpt-oss-20b needs about 16 GB of free memory.

### 2. Configure

```bash
cp .env.example .env    # then change POSTGRES_PASSWORD
```

Pick the provider for chat and for embeddings:

```bash
LLM_PROVIDER=lmstudio          # or ollama
EMBEDDING_PROVIDER=lmstudio    # or ollama
```

Each provider has two URLs, because inside a container `localhost` is the container itself:

| Setting | Used by | Default |
|---|---|---|
| `LMSTUDIO_BASE_URL` / `OLLAMA_BASE_URL` | code you run on your machine (tests, scripts) | `http://localhost:1234/v1` / `http://localhost:11434/v1` |
| `LMSTUDIO_DOCKER_BASE_URL` / `OLLAMA_DOCKER_BASE_URL` | the `ingest` and `app` containers | `http://host.docker.internal:1234/v1` / `:11434/v1` (server on this machine) |

If the LLM server runs on **another machine**, set both to its LAN address, e.g. `http://192.168.1.57:1234/v1`
(LM Studio needs "Serve on Local Network"; Ollama needs `OLLAMA_HOST=0.0.0.0`). Prefer the IP to a `.local` name:
Python tries the IPv6 address first and can wait a full timeout before falling back. The model ids in `.env`
(`LMSTUDIO_MODEL`, `OLLAMA_MODEL`, …) must match what the server lists.

Switching `EMBEDDING_PROVIDER` (or the embedding model) is safe: vectors are stored per model, the next `ingest`
embeds everything for the new model, and searches only ever read the configured model's vectors.

### 3. Start

```bash
docker compose up -d --build
docker compose logs -f ingest app     # watch the pipeline, then the app start
```

Open <http://localhost:8000> for the web UI, <http://localhost:8000/docs> for the API, and
<http://localhost:8000/health> for the health checks.

### 4. What each service does

| Service | What it does | Lifetime |
|---|---|---|
| `postgres` | Postgres 16 + pgvector: lexicon tables, grammar JSONB, `gold` schema, embeddings, analytics star schema | always on (volume `raej_pgdata`) |
| `ingest` | `python -m db.init_db` then `python -m app.pipeline run ...`: Bronze → Silver → Silver Parquet → Gold (PySpark) → load Gold → embed. About 50 s the first time (embeddings), about 10 s after that (nothing changed) | one-shot, must exit 0 |
| `app` | FastAPI + Uvicorn on port 8000 (`APP_PORT`). Loads the dictionary into memory at startup and refuses to start if the database is empty or doesn't match the last ingest; reads grammar rules from Postgres on every request | starts after `ingest` succeeds |

Pipeline outputs are written to `data/bronze/`, `data/silver/` and `data/gold/` on your machine (git-ignored), so you
can look at the files.

### 5. Optional: use your own Postgres instead of the bundled one

Your server needs **Postgres 16+ with the pgvector extension** (the `pgvector/pgvector:pg16` image has it). If pgvector
is missing, `init_db` stops before changing anything and says so (exit code 2).

1. Create an empty database and a user that owns it (the user must be allowed to run `CREATE EXTENSION vector`, or
   create the extension once yourself as a superuser).
2. In `.env`, set the connection and switch compose to external mode:

   ```bash
   POSTGRES_HOST=localhost              # for tools you run on this machine
   POSTGRES_DOCKER_HOST=host.docker.internal   # the same server as seen from a container (not "localhost")
   POSTGRES_PORT=5432
   POSTGRES_USER=raej
   POSTGRES_PASSWORD=...
   POSTGRES_DB=raej
   COMPOSE_FILE=docker-compose.yml:docker-compose.external-db.yml
   ```

   If the server is on another machine, set `POSTGRES_DOCKER_HOST` (and `POSTGRES_HOST`) to its address.
3. `docker compose up -d --build`. The bundled `postgres` service is not started; `ingest` creates the schema in your
   database and loads it, then `app` starts.

Without `COMPOSE_FILE` in `.env`, the same thing is
`docker compose -f docker-compose.yml -f docker-compose.external-db.yml up -d --build`. If port 8000 is taken, set
`APP_PORT` in `.env`.

## Using it

**Web UI:** type text, pick From/To, and tick *Round trip* to also translate the result back and see a similarity
score. *How we got this* shows the dictionary entries, grammar rules, unknown words and word analyses that were
sent to the model.

**API:**

```bash
curl -s localhost:8000/api/translate -H 'Content-Type: application/json' \
  -d '{"text": "The dog sleeps in the house.", "source_lang": "en", "target_lang": "yopowi", "round_trip": true}'
```

The response includes `translation`, `back_translation`, `round_trip_score`, `entries`, `rules_used`, `oov`,
`analyses`, `validity`, `latency_ms`, `timings` and `model`. Errors are JSON with an `error` message:

| Status | Meaning |
|---|---|
| 400 | empty text or an unsupported language pair |
| 422 | none of the words are in the dictionary |
| 502 | the model did not return valid JSON, even after one repair request |
| 503 | the LLM is not reachable (for example, LM Studio or Ollama is stopped) |

Each translation is logged as a row in `fact_translation`, the analytics star schema.

## Tests

Tests are written test-first and run **inside the app container**, so they match the deployed environment.

```bash
docker compose run --rm app pytest -m "unit or db or spark"   # no LLM server needed
docker compose run --rm app pytest -m "live or e2e"           # needs the LLM server(s) and the running stack
```

Add `--no-deps` after `--rm` to skip re-running `ingest` first. The live tests call LM Studio and Ollama (one test
each for the provider itself); to run the whole live suite on Ollama, add
`-e LLM_PROVIDER=ollama -e EMBEDDING_PROVIDER=ollama`. The LM Studio CLI test (`app/llm/lmstudio_cli.py`) is opt-in:
`-e RAEJ_LIVE_LMSTUDIO=1`. Every test needs a marker, or the commands above skip it.

| Marker | What it needs |
|---|---|
| `unit` | nothing (fake LLM; lexicon and grammar built from the source files) |
| `db` | Postgres (each run creates and drops its own test database) |
| `spark` | Java + PySpark (in the container) |
| `live` | LM Studio and/or Ollama |
| `e2e` | `docker compose up` running |

## Evaluation

```bash
docker compose run --rm app python -m evaluation.run_eval --provider lmstudio --tag my-run
# on Ollama (chat and embeddings; run ingest with EMBEDDING_PROVIDER=ollama first):
docker compose run --rm -e LLM_PROVIDER=ollama -e EMBEDDING_PROVIDER=ollama app \
  python -m evaluation.run_eval --provider ollama --tag my-ollama-run
```

This writes `evaluation/results/my-run.json` and adds `fact_translation` rows. Metrics:

- **RT**: round-trip fuzzy score (the main metric).
- **YV**: share of output words that are real target-language words.
- **E1**: retrieval on vs off.
- **E2**: accuracy on 200 dictionary words.
- **R@5**: vector recall for 30 synonyms not in the dictionary.
- **LAT**: latency.

`--limit N` and `--skip-e1 / --skip-e2 / --skip-r5` make shorter runs. A full run took 7–27 minutes in our runs (LM Studio on
an M4 mini, Ollama on a MacBook); it depends mostly on the LLM server's settings and how busy the machine is. `python -m evaluation.threshold_probe` re-measures the vector
similarity threshold (0.80) for the configured embedding model. The reference sentences and probes in
`evaluation/test_sentences/` are drafts for the team to review.

## Loading another language

Nothing is hard-coded to Yopowi. If only one language is loaded, the app and the evaluation use it; with several,
set `RAEJ_LANG_CODE`. To load another Vulgar Lang export, set `RAEJ_LANG_CODE`, `RAEJ_LANG_NAME`,
`RAEJ_DICTIONARY` and `RAEJ_VULGAR` in `.env`, or run:

```bash
docker compose run --rm ingest python -m app.pipeline run --lang-code <code> --lang-name <Name> \
  --dictionary data/conlang/<file>.csv --vulgar data/conlang/<file>.vulgar
```

## Useful commands

```bash
docker compose down -v                   # stop and wipe the database volume
docker compose run --rm ingest           # re-run the pipeline (skips unchanged files and embeddings)
docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < db/queries.sql   # demo queries
```

`setup.sh` installs Docker and the GitHub CLI on a fresh machine (Amazon Linux, Ubuntu, macOS or Windows/Git Bash).
