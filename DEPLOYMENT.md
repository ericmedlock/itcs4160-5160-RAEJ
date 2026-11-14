# RAEJ Deployment

How the RAEJ Sprint 2 framework is built, configured and run. For the code
layout and design, see [ARCHITECTURE.md](ARCHITECTURE.md).

Later sprints: [README-SPRINT3.md](README-SPRINT3.md) (translation, Ollama) and
[README-SPRINT4.md](README-SPRINT4.md) (the `spark` service: Spark pipeline,
Spark SQL, Spark ML). The current architecture diagram is
[docs/architecture_sprint4.png](docs/architecture_sprint4.png).

## 1. Architecture overview

RAEJ translates between English and a constructed language (Yopowi) using
only a dictionary and a grammar reference. The full design is a
retrieval-augmented pipeline: look up the relevant dictionary words and
grammar rules in PostgreSQL, then give only that context to an LLM.

The Sprint 2 framework runs the first slice of that design. A web page lets
the user pick an English word. The backend looks it up in the Yopowi
dictionary with one SQL query and shows the matches, with no LLM involved.

This is the architecture diagram from our CIO preview slide 11 (dashed
parts are Sprint 3 work):

![RAEJ architecture](docs/architecture.png)

The two services that run today, in more detail:

```text
  Browser
     │  http://localhost:8000
     ▼
┌──────────────────────────────┐        ┌───────────────────────────────┐
│ python-app                   │  SQL   │ postgres                      │
│ FastAPI + Jinja2 page        │───────►│ PostgreSQL 16 + pgvector      │
│  /            word lookup    │ :5432  │  lang, pos, lexeme, sense     │
│  /translate   lookup result  │        │  (Yopowi dictionary)          │
│  /health      liveness       │        │                               │
│  /health/db   SELECT version │        │ volume: postgres_data         │
└──────────────────────────────┘        └───────────────────────────────┘
          (Docker network app_net)
```

The frontend is a server-rendered page served by the same FastAPI backend,
so one container serves both.

## 2. Services and ports

| Service | Image / language | Container port | Host port | Internal or exposed |
| --- | --- | --- | --- | --- |
| `python-app` | Built from `app/Dockerfile`: Python 3.14 (`python:3.14-slim`), FastAPI + Uvicorn | 8000 | 8000 | **Exposed.** Serves the web page and the API |
| `postgres` | `pgvector/pgvector:pg16` (PostgreSQL 16 with pgvector 0.8) | 5432 | 5432 | **Exposed** for local development tools. Only `python-app` needs it, over the internal `app_net` network |
| `spark` (Sprint 4) | Built from `app/Dockerfile.spark`: Python 3.11, Java 11 (Temurin), PySpark 3.5.0 | none | none | **Internal, run on demand** (profile `pipeline`): `docker compose --profile pipeline run --rm spark ...`; mounts the repo at `/repo`. See [README-SPRINT4.md](README-SPRINT4.md) |

Both services are on one bridge network, `app_net`. The app reaches the
database at host name `postgres`, port 5432.

## 3. Data and storage

PostgreSQL is the only data service. It holds the relational dictionary, the
grammar rules (as JSONB) and the vectors (pgvector) in one database.

| Table(s) | Stores | Sprint 2 contents |
| --- | --- | --- |
| `lang`, `pos` | Languages and part-of-speech codes | 1 language (Yopowi), 12 parts of speech |
| `lexeme` | One row per dictionary word: spelling, IPA, part of speech | 3,015 words |
| `sense` | One row per English meaning of a word | 4,402 meanings |
| `v_gloss_candidates` (view) | English meaning → Yopowi word, used by the page's lookup | — |
| `derivation`, `derivation_part` | How derived words are built | Empty |
| `grammar_rule` | Grammar rules as JSONB documents | Empty |
| `sense_embedding` | One 768-dimension vector per meaning (pgvector) | Empty |
| `fact_translation`, `dim_*` | Translation and evaluation logging (star schema) | Empty |

**Persistence:** data lives in the Docker named volume `postgres_data`,
mounted at `/var/lib/postgresql/data`. Docker prefixes the volume name with
the project folder, for example `itcs4160-5160-raej_postgres_data`. It
survives `docker compose down` and restarts. It is deleted only by
`docker compose down -v`.

**Initial data:** `db/raej_demo_seed.sql` is a SQL dump of the schema plus the
Yopowi dictionary.
- **New volume:** Compose mounts the dump into the Postgres init folder, so a new volume loads it automatically.
- **Existing empty database:** `./setup.sh` loads the dump if the tables are missing.
- **Another Postgres:** load it by hand into an empty database that has pgvector available: `psql -U <user> -d <db> -f db/raej_demo_seed.sql`

The app container keeps no data of its own.

## 4. Configuration

Settings come from a `.env` file in the repo root. Copy it from
`.env.example`, which has placeholder values only. `.env` is git-ignored.

| Variable | Used by | Purpose |
| --- | --- | --- |
| `POSTGRES_USER` | postgres, python-app | Database user. Postgres creates it on first start; the app logs in with it |
| `POSTGRES_PASSWORD` | postgres, python-app | That user's password |
| `POSTGRES_DB` | postgres, python-app | Database name |
| `POSTGRES_HOST` | python-app | Database host. Compose sets it to `postgres`; the `.env` value (`localhost`) is for running the app outside Docker |
| `POSTGRES_PORT` | python-app | Database port. Compose sets it to `5432` |

The `LLM_PROVIDER`, `LMSTUDIO_*` and `OPENAI_*` variables in `.env.example`
are commented out. No LLM is part of the Sprint 2 stack, and Compose passes
none of them to the containers.

## 5. Running locally on Docker

**Requirements:** Docker with the Compose plugin (Docker Desktop on
macOS/Windows), `git`, `curl`, and free ports 8000 and 5432.

### Get the code

The repository is private: <https://github.com/ericmedlock/itcs4160-5160-RAEJ>.
You need collaborator access (team members and the instructor, `qcheng1-prog`).

```bash
git clone https://github.com/ericmedlock/itcs4160-5160-RAEJ.git
cd itcs4160-5160-RAEJ               # all commands below run from the repo root
```

### Start

**One command:** this starts the stack, makes sure the data is loaded,
checks every endpoint, and prints the URLs.

```bash
./setup.sh
```

**By hand:**

```bash
cp .env.example .env              # optional: change POSTGRES_PASSWORD
docker compose up -d --build      # or: docker compose up   (foreground)
```

### Check

```bash
docker compose ps                         # postgres "healthy", python-app "Up"
curl http://localhost:8000/health         # {"status":"ok"}
curl http://localhost:8000/health/db      # runs SELECT version() on PostgreSQL
curl -X POST -d word=water http://localhost:8000/translate | grep yald
docker compose logs -f python-app         # app logs (Ctrl-C to stop following)
```

In a browser:
- http://localhost:8000/ is the word lookup page. Pick a word and click **Translate**.
- http://localhost:8000/health is the backend liveness check.
- http://localhost:8000/health/db shows the database query and its result.

To see the failure path, run `docker compose stop postgres`. Then
`/health/db` returns 503 and says the query could not run. Run
`docker compose start postgres` to recover.

### Stop

```bash
docker compose down        # stop and remove containers; keeps the data volume
docker compose down -v     # also delete the database volume (next start reloads the seed)
```

## 6. Deploying to the k3s private cloud

*Placeholder: the instructor will add this section after deploying the
system to the course k3s cluster.*

## 7. Known issues and next steps

### Known issues

- **Scope of the demo:** it translates single words, English → Yopowi only, by exact match on one of 15 words in a dropdown. Sentences and the reverse direction don't work yet.
- **No LLM:** nothing in the stack calls one. The LLM client adapters (`app/llm/`) are stubs, and the LLM settings are deprecated for this sprint.
- **Empty tables:** grammar rules, word derivations and vectors are not loaded yet (`grammar_rule`, `derivation`, `sense_embedding` are empty), so there is no grammar handling or semantic search.
- **Seed loading:** the seed loads automatically only when the database volume is new. An existing volume needs `./setup.sh`, or `docker compose down -v` and then start again.
- **Ports:** Postgres port 5432 is published to the host for development. In a shared environment, remove that mapping so only `python-app` can reach the database.
- **Default password:** `.env.example` uses `changeme`. Set a real password in `.env` for any shared deployment.
- **Development-only mount:** `python-app` mounts `./app` from the host so code changes apply without a rebuild. The image already contains `app/`, so a cluster deployment should drop that mount.
- **Unpinned Python dependencies:** `requirements.txt` has no versions, so a later image build may pull newer packages.

### Next steps (Sprint 3, 23 Oct – 5 Nov)

The goal is the RAG translation pipeline in both directions, plus an
evaluation of full-context baseline vs. RAG. We'll do as much of this as we
can in Sprint 3; some items may carry into Sprint 4.

| Key | Work item |
| --- | --- |
| SCRUM-89 | Translation pipeline end to end: English → Yopowi |
| SCRUM-88 | Prompt assembly: full-context and RAG modes from shared renderers |
| SCRUM-86 | Grammar concepts: identify what a sentence needs (LLM) and fetch the rules (SQL) |
| SCRUM-122 | Team-supplied grammar conventions (possessive word order) loaded as grammar rules |
| SCRUM-91 | Web UI: enter a sentence, see the translation and the words/rules used |
| SCRUM-112 | Reverse direction: Yopowi → English translation |
| SCRUM-94 | Full-context baseline vs. RAG: build the baseline context file |
| SCRUM-113 | Evaluate full-context baseline vs. RAG on the gold-standard set |
| SCRUM-106 | Build a full working reference prototype to surface issues early |
| SCRUM-111 | Sprint 3 project report |

Several of these bring an LLM back into the stack. That will add an LLM
service, or an external LLM endpoint, plus its configuration to this
document.
