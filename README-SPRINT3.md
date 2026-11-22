# RAEJ: Sprint 3 setup

These steps upgrade a running Sprint 2 setup (Docker Compose: Postgres +
pgvector and the app on port 8000) to Sprint 3. Your existing database is kept.
On a fresh clone, run the [README.md](README.md) quick start (`./setup.sh`) first,
then steps 4–8 here (skip step 3).
If you run your own Postgres instead of Docker, see step 9.

**To test it:** once setup is done, open <http://localhost:8000/> (the root URL
on the app's default port, 8000) to launch the new web UI, where you can translate
a sentence in either direction. If you changed the app's port in
`docker-compose.yml`, use `http://localhost:<your port>/` instead.

## 1. What's new in Sprint 3

- **Translation, English → Yopowi**, with retrieval (RAG): only the dictionary
  words and grammar rules the sentence needs go into the LLM prompt.
- **Yopowi → English**, preliminary: words are matched by spelling.
- **JSON API** (`POST /api/translate`), documented at <http://localhost:8000/docs>.
- **Sentence page** at <http://localhost:8000/>, with the words and grammar rules used.

## 2. Requirements

- Docker with Docker Compose
- [Ollama](https://ollama.com) on the same machine
- Python 3.10 or newer on the host (for `db/load_db.sh`; it makes its own small virtualenv)

## 3. Update the code

Existing checkout only (a fresh clone already has the current code):

```bash
git pull
```

## 4. Ollama

> **The chat model used by the students was gpt-oss:20b (OpenAI's open-weight 20B model). All results were tested only with this model and Nomic embeddings (nomic-embed-text). We recommend loading this model in Ollama.**

```bash
ollama pull gpt-oss:20b
ollama pull nomic-embed-text
```

Other chat models (e.g. Qwen) may work but are untested.

**IMPORTANT: the chat model needs at least 8192 tokens of context.** With
less, Ollama cuts the prompt (the dictionary words and grammar rules are
lost), and you get errors, empty replies or poor translations. Set it for the
Ollama server, then restart Ollama:

- **Any OS, Ollama started by hand:** stop the running Ollama (on macOS quit
  the menu-bar app), then

  ```bash
  OLLAMA_CONTEXT_LENGTH=8192 ollama serve
  ```

- **Linux, Ollama as a systemd service:** `sudo systemctl edit ollama`, add

  ```ini
  [Service]
  Environment="OLLAMA_CONTEXT_LENGTH=8192"
  Environment="OLLAMA_HOST=0.0.0.0"
  ```

  then `sudo systemctl restart ollama`.

Check it after the first translation: `ollama ps` shows `gpt-oss:20b` with
`CONTEXT 8192` (or more).

**Linux only:** the app container reaches Ollama through the Docker bridge,
not through `localhost`, so Ollama must listen on all addresses:
`OLLAMA_HOST=0.0.0.0` (as above, or `OLLAMA_HOST=0.0.0.0 OLLAMA_CONTEXT_LENGTH=8192 ollama serve`).
By default it listens on 127.0.0.1 only, which the container can't reach.
Don't expose port 11434 to the internet (firewall it if the server is public).
Docker Desktop (macOS, Windows) needs nothing extra.

## 5. Settings (`.env`)

Keep your `POSTGRES_*` lines (including `POSTGRES_HOST=localhost`; inside
Docker it is replaced automatically). Set these lines in `.env` (replace the
`LLM_PROVIDER`, `LLM_MODEL` and `SIMILARITY_THRESHOLD` lines that came from
`.env.example`; add `EMBED_PROVIDER`):

```bash
LLM_PROVIDER=ollama                 # chat model server
LLM_MODEL=gpt-oss:20b               # chat model, as `ollama list` names it
EMBED_PROVIDER=ollama               # embedding server (Ollama's nomic-embed-text)
SIMILARITY_THRESHOLD=0.68           # vector-search cutoff calibrated for Ollama's nomic-embed-text
# Optional; these are the defaults (Ollama on this machine, as seen from inside Docker):
# DOCKER_LLM_BASE_URL=http://host.docker.internal:11434/v1
# DOCKER_EMBED_BASE_URL=http://host.docker.internal:11434/v1
```

`.env.example` lists every setting with comments.

## 6. Rebuild and start the app

```bash
docker compose up -d --build
```

The first build takes a few minutes (it installs the English parser model).

## 7. Update the database

```bash
db/load_db.sh
```

It reads `.env`, inspects the database and only adds what is missing: the
Sprint 3 schema upgrades, the dictionary supplement, grammar rules and team
conventions, then one Nomic vector per dictionary sense. Nothing is dropped;
your existing data is kept. Embedding the 4424 senses takes about a minute the
first time (32–54 s in our test on an Apple Silicon Mac; longer on CPU only);
running the script again changes nothing. A long list of "Ambiguous base of
..." warnings while the dictionary loads is normal. The output starts and ends
like this:

```text
Inspecting what the database already has ...
  schema:      grammar_rule.kind doesn't allow 'convention' -> update (nothing dropped)
  ...
  embeddings:  ollama/nomic-embed-text: 0 of 4424 senses -> embed the rest
...
Embedding new or changed senses (a few minutes the first time) ...
  embedding took 54 s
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

**Check:** the "Verifying" block must show `grammar_rule 72` (68 from the grammar source + 4 team
conventions) and `convention rules 4` (`db/load_db.sh --check` shows the same counts later). 68 means
this step was skipped: a fresh Docker database starts from `db/raej_demo_seed.sql`, which has the 68
grammar rules but no conventions, supplement or vectors, and only `db/load_db.sh` adds them. (The
translation page shows only the rules given for that sentence, e.g. 11, not the total.)

`db/load_db.sh --check` reports what it would do and changes nothing. If it
warns that the embedding server can't be reached, start Ollama, run
`ollama pull nomic-embed-text` and run it again; translation also works without
vectors, with exact dictionary matches only.

## 8. Try it

- Open <http://localhost:8000/> (the root URL) to launch the new web UI. With **English → Yopowi** selected, translate
  `My mother will buy a blue umbrella at the market.`
  Switch to **Yopowi → English** and translate `Al kigch mba gelub akhu ngolt khablodi chu.`
  The first translation can take a minute while Ollama loads the model; after
  that, about 10–20 s per sentence in our test. The Sprint 2 word lookup page
  is now at <http://localhost:8000/lookup>.
- Open <http://localhost:8000/docs> for the API.
- <http://localhost:8000/health> should show `"postgres": true` and `"llm": true`.
- From the command line:

  ```bash
  curl -s -X POST http://localhost:8000/api/translate \
    -H 'Content-Type: application/json' \
    -d '{"text": "My mother will buy a blue umbrella at the market.", "direction": "en_to_target", "lang": "yopowi"}'
  ```

  `direction` is `en_to_target` or `target_to_en`. The reply has the
  translation, `words_used` and `rules_used`.

## 9. Without Docker (your own Postgres)

Your Postgres needs the pgvector extension. In `.env`, set `POSTGRES_HOST`,
`POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` for your
server, plus the step 5 lines. Then:

```bash
db/load_db.sh
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m spacy download en_core_web_sm
uvicorn app.main:app --env-file .env --port 8000
```

Outside Docker the app talks to Ollama at `http://localhost:11434/v1`
(the provider default), so the `DOCKER_*` settings are not used.

## 10. Troubleshooting

| Symptom | Fix |
|---|---|
| Translation shows "LLM unavailable" or `/health` has `"llm": false` (Docker) | Ollama isn't reachable from the container. Check `ollama list` works on the host. Linux: set `OLLAMA_HOST=0.0.0.0` (step 4) and restart Ollama. If Ollama runs on another machine, or you use LM Studio (`http://host.docker.internal:1234/v1`), set `DOCKER_LLM_BASE_URL` / `DOCKER_EMBED_BASE_URL` in `.env`, then `docker compose up -d`. |
| Translations are cut off, empty, nonsense, or the request errors after a long wait | Context too small: set `OLLAMA_CONTEXT_LENGTH=8192` (step 4), restart Ollama, check `ollama ps`. |
| "Configuration error: ... LLM_MODEL ..." | `LLM_MODEL` missing in `.env`: set it (step 5), then `docker compose up -d`. |
| `docker compose up` says port 5432 or 8000 is already allocated | Another Postgres or app is using it. Stop it, or change the left-hand port in `docker-compose.yml` (e.g. `"5433:5432"`, and `POSTGRES_PORT=5433` in `.env`). |
| `docker compose up` says the container name "/postgres" (or "/python-app") is already in use | Another container has that name (e.g. your own Postgres). Stop or rename it, or change `container_name` in `docker-compose.yml` (for `postgres`, also the two `docker inspect ... postgres` calls in `setup.sh`). |
| `db/load_db.sh --check` shows 68 grammar rules (not 72), English → Yopowi outputs ignore the possessive, future and question conventions | The team conventions aren't loaded (the seed SQL predates them): run `db/load_db.sh` (step 7). |
| `db/load_db.sh` warns "embedding skipped" | Start Ollama, `ollama pull nomic-embed-text`, run `db/load_db.sh` again (it embeds only what's missing). |
| English words with no exact dictionary match are listed as unknown | No vectors for this embedding model, or `SIMILARITY_THRESHOLD` is not the Ollama value (step 5). Run `db/load_db.sh`; `--check` shows `ollama/nomic-embed-text: N of N senses`. |
| `/health` has `"postgres": false`, or `db/load_db.sh` "cannot connect to Postgres" | Postgres isn't running or `POSTGRES_*` in `.env` is wrong: `docker compose ps`, `docker compose up -d`. |
| App container keeps restarting with "Can't find model 'en_core_web_sm'" | The image is from Sprint 2: `docker compose up -d --build`. |
| The same request gives different translations from run to run (even at temperature 0 with a seed), or the first translation after the model is (re)loaded differs from later ones | LM Studio is running the model with parallel > 1: batched decoding is not repeatable. Load gpt-oss-20b with parallel = 1 (`lms load openai/gpt-oss-20b -c 40960 --parallel 1`, or set Parallel to 1 in the model's load settings); then 3 runs of the 25 gold sentences were identical in both directions, including the first call after a reload. A warm-up request does not help with parallel > 1. Ollama (untested; verified only on LM Studio): set `OLLAMA_NUM_PARALLEL=1` before `ollama serve`. |
| The page shows "Translating…" for a long time | Known limitation: the page has no timeout of its own. If the LLM hangs, the page waits up to the server's 120 s timeout (`LLM_TIMEOUT_SECONDS`), then shows the error. |
