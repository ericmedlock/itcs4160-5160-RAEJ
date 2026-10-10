# RAEJ Prototype Build Log

Append-only. One entry per significant event (format: build plan section 10.1).

---

## 2026-10-10 17:40 · Phase pre · Preflight gate
- Type: gate
- What: Ran preflight checks P1–P16 from the build plan section 3 on Eric's Mac.
- Evidence (trimmed):
  - P1 git: on `finished_prototype` @ `670ea5a`, level with origin; `docs/` was untracked → committed as `776da15`.
  - P2 Docker Desktop 29.7.2, `docker compose version` → v5.5.1 (plan says "v2"; v5 is the newer line, works).
  - P3 `uname -m` → arm64; Docker VM → aarch64.
  - P4 5432 and 8000 free; 1234 held by LM Studio (expected).
  - P5 `/api/v0/models`: `openai/gpt-oss-20b` state=loaded; `text-embedding-nomic-embed-text-v1.5` state=loaded.
    Note: `/v1/models` lists all *downloaded* models (19), so it cannot prove a model is loaded. Use `/api/v0/models` or `lms ps`.
  - P6 chat: `content: 'pong'`, plus a **separate `message.reasoning` field** (`'User wants just "pong".'`),
    `usage.completion_tokens_details.reasoning_tokens: 6`. `reasoning_effort: "low"` accepted without error.
  - P7 embeddings: dimension **N = 768** → matches `vector(768)`; no schema change.
  - P8 `docker run --rm curlimages/curl -s http://host.docker.internal:1234/v1/models` → model list. Works with and
    without `--add-host host.docker.internal:host-gateway`. No "Serve on Local Network" needed even though LM Studio
    listens on localhost only.
  - P9 gpt-oss-20b loaded context **8,192** (max 131,072); embedding model 2,048.
  - P10 `pgvector/pgvector:pg16` and `python:3.12-slim` pull as linux/arm64. `python:3.12-slim` is **Debian 13 trixie**.
  - P11 `apt-get install openjdk-17-jre-headless` → `E: Package 'openjdk-17-jre-headless' has no installation candidate`
    (trixie only has openjdk-21 and -25). `openjdk-21-jre-headless` → `openjdk version "21.0.12.1"`.
  - P12 (3.12 image + Java 21): pyspark 4.2.0, pandas 3.0.6, pyarrow 26.0.0, spacy 3.8.16, en_core_web_sm 3.8.0.
    Local Spark window function + Parquet round-trip OK. Warning: `PySpark does not yet fully support pandas >= 3.0.0`.
  - P13 CSV: BOM present, 3,015 rows, 4 columns; depth-0 sense split = 4,402 (naive 4,416). `.vulgar` has
    grammarEditor (227 ops), derivationalAffixes (14), spellingRules (7), derivedWords (353 lines).
  - P14 84 GiB free on host; Docker VM 1.7 TB free.
  - P15 host `.venv` (Python 3.14.7): `OSError: [E050] Can't find model 'en_core_web_sm'`. In a container: `7 passed`.
  - P16 `OPENAI_API_KEY` not set.
- Follow-up for the team: PySpark 4.x needs Java 17/21; on current Debian slim images it must be 21.

## 2026-10-10 17:55 · Phase pre · Decisions from Eric before starting
- Type: divergence
- What / reason:
  1. **Python 3.14, not 3.12** (plan section 5 locked 3.12). Eric preferred 3.14 unless there was a strong reason.
     Verified on `python:3.14-slim` + Java 21: pyspark 4.2.0 window + Parquet + `toPandas()` OK, spaCy 3.8.16 OK,
     `pandas<3` installs (2.3.3). The plan's reason ("3.14 is too new for pyspark/spaCy wheels") did not hold.
  2. **LM Studio is the only provider used and tested.** The OpenAI adapter is kept (Eric's choice) but is not
     exercised by any test. P16 is N/A.
  3. **OpenJDK 21** instead of 17 (P11 result; allowed by "or whatever P11 proved").
  4. **pandas pinned `<3`** because of the PySpark warning in P12.
  5. Eric's local `.env`: set `LLM_PROVIDER=lmstudio`, removed stale `MONGO_*` / `OLLAMA_*` lines (backup kept outside the repo).
- Plan issues recorded (not fixed in the plan):
  - The schema PDF says "14 present/past agreement prefixes"; the data has 12 (6 persons × 2 tenses). The spec's 34 affix total is right.
  - Separate grammar tables reuse the Quill row id `row-0000`. The parser must start a new table at each non-table line
    (spec 7.1), or the Future/Perfect/Passive/... single-row tables merge into the verb matrix.

## 2026-10-10 18:20 · Phase 0 · Environment and skeleton built
- Type: build
- What: `app/Dockerfile` (python:3.14-slim, openjdk-21-jre-headless, curl, procps, `JAVA_HOME=/opt/java`,
  `spacy download en_core_web_sm`), `requirements.txt` (+pyspark>=4.2,<5, pandas>=2.3,<3, pyarrow, rapidfuzz, httpx,
  python-multipart), `pyproject.toml`, `docker-compose.yml` (postgres → ingest → app), `.env.example`, `.dockerignore`,
  `pytest.ini` (markers unit/db/spark/live/e2e), `tests/conftest.py` (fresh DB per session, schema via `db.init_db`),
  `db/connection.py`, `tests/test_smoke.py`.
- Tests first: `tests/test_smoke.py` run against the OLD image → `7 failed, 4 passed`
  (ModuleNotFoundError pyspark/pandas/pyarrow/rapidfuzz, OSError E050 spaCy model, FileNotFoundError java, JAVA_HOME None).

## 2026-10-10 18:20 · Phase 0 · Problems found and fixed
- Type: problem
- Problem: the old Dockerfile did `WORKDIR /srv` + `COPY . /srv/app`, so the repo root landed at `/srv/app` and
  `uvicorn app.main:app` would import the repo's top-level hello-world `main.py`, not FastAPI.
  It only worked because compose bind-mounted `./app:/srv/app` over it.
  Fix: `WORKDIR /srv/raej` + `COPY . .`; no code bind mount in compose.
- Problem: no `.dockerignore`, so `COPY . .` would have copied the 482 MB macOS `.venv` and `.env` (secrets) into the image.
  Fix: added `.dockerignore`.
- Problem: an existing volume `itcs4160-5160-raej_postgres_data` (old schema, different credentials) would make the
  new Postgres reject the `.env` credentials. Fix: new volume name `raej_pgdata`; old volume left untouched.
- Problem: `docker compose run app` starts `ingest` first (depends_on), and `ingest` can't succeed until Phase 2.
  Workaround until then: `docker compose run --rm --no-deps app pytest ...` with `docker compose up -d postgres`.
- Follow-up for the team: check what your Dockerfile actually copies; a bind mount can hide a broken image.

## 2026-10-10 18:20 · Phase 0 · Decisions
- Type: decision
- `requirements.txt` is the single source of truth; `pyproject.toml` reads it via setuptools `dynamic` dependencies.
  Removed the stale `uv.lock` (it locked zero dependencies).
- Compose service renamed `python-app` → `app` (plan commands use `app`). Fixed `container_name`s removed so they
  can't clash with Eric's other projects.
- `LMSTUDIO_BASE_URL` is fixed to `http://host.docker.internal:1234/v1` inside compose (Eric's `.env` says localhost for host use).
- Env name `LMSTUDIO_EMBED_MODEL` (plan name). Eric's `.env` has `LMSTUDIO_EMBEDDING_MODEL`; compose defaults to the same model id.
- `./data` is bind-mounted into `ingest`/`app`, so Bronze/Silver/Gold files are visible to the team on the host (git-ignored).
- `RAEJ_REQUIRE_DB=1` in containers: `db` tests fail instead of skipping if Postgres is unreachable.
- `langchain-community` kept for now; decided in Phase 3.

## 2026-10-10 18:25 · Phase 0 · Gate
- Type: gate
- Evidence:
  - `docker compose config --quiet` → OK; `docker compose build` → `Image raej-app Built`.
  - `docker compose run --rm --no-deps app pytest -m unit -q` → `18 passed, 8 deselected in 0.91s`
    (11 smoke + 7 lemmatizer; the 8 deselected are the old `pass # TODO` stubs, replaced in later phases).
  - `docker compose up -d --wait postgres` → `Healthy`; `CREATE EXTENSION IF NOT EXISTS vector` → `CREATE EXTENSION`,
    extversion `0.8.7`, `PostgreSQL 16.15 ... aarch64`.

## 2026-10-10 19:05 · Phase 1 · Storage and ingestion built
- Type: build
- What: `db/postgres_schema.sql` (replaced with the reference schema), `db/analytics_schema.sql`, `db/init_db.py`
  (applies both, seeds 12 pos rows, retries the connection), `db/queries.sql` (Q1–Q4),
  `app/ingestion/parse_dictionary.py` (split_senses, normalize_gloss, source_row_hash, parse_dictionary_source,
  parse_recipe, recipe_fits, choose_recipe, parse_derivations), `app/ingestion/parse_grammar.py` (flatten_ops,
  parse_allomorphs, apply_orthography, parse_grammar_editor, parse_grammar_source, compute_collisions),
  `app/ingestion/load.py` (upsert_lang, load_lexicon, delete_stale_lexemes, load_derivations, load_grammar),
  `app/ingestion/run_ingestion.py` (one transaction per language, IngestReport, argparse CLI),
  `app/models/schemas.py` (LexemeRecord, SenseRecord, DerivationRecord, DerivationPart, GrammarRuleRecord, IngestReport;
  `language` → `lang`).
- Tests first: `tests/test_ingestion.py` replaced the placeholder. First run → `ImportError: cannot import name
  'choose_recipe'` (nothing implemented yet). One test (`test_ambiguous_base_prefers_candidate_inside_the_word`) was
  written right after its code, not before; it passes and covers the divergence below.

## 2026-10-10 19:05 · Phase 1 · Spec gaps found in the real data
- Type: problem
- Recipe `interrupt : v = between-break:v` breaks the spec grammar (`chunk := base ("-" AFFIX)*`): `break:v` is not an
  affix. Fix: a hyphen followed by a non-ALL-CAPS token starts another base (this is what produced 406 base parts in
  the reference loader).
- The CSV header's first column is the language name (`Yopowi`). Reading it by name would hard-code the language, so
  columns are read by position.
- `articles: none` is not a `.vulgar` setting; it only appears as prose in the `Articles` section
  ("has no definite article ... or indefinite article"). Derived from that section's text; `unknown` if the section is
  missing, `see_notes` otherwise.
- `adjectiveOrder.radioID` / `prePostPosition.radioID` are mapped (`afterAdjOrder` → `after_noun`); unknown values are
  kept as-is with a warning.
- Follow-up for the team: Vulgar Lang exports are template-shaped; another language may need new caption/radio mappings.

## 2026-10-10 19:05 · Phase 1 · Divergence: ambiguous derivation bases
- Type: divergence
- What: spec 6.4 says an ambiguous base takes the lowest lexeme_id. In the real data 62 bases are ambiguous and
  "lowest" often picks the wrong word (e.g. `study:v` → `gegch`, a 14-sense hub, instead of `kilt`).
- Fix: prefer the candidate whose IPA (stress removed) is inside the derived word's IPA; fall back to lowest. Each
  case is still logged as a warning saying which rule decided it ("form match" or "lowest").
- Impact: no count changes (406 base parts resolved, 0 unresolved); better data for Yopowi→English explanations.
- Also: the 3 conflicting recipes are resolved exactly as the spec expects (recently → late-ADVERB,
  spelling → spell-PRODUCT.OF, logical → logic-RELATING.TO); 4 ambiguous heads as expected.

## 2026-10-10 19:10 · Phase 1 · Gate
- Type: gate
- Evidence:
  - `python -m db.init_db && python -m app.ingestion.run_ingestion --lang-code yopowi --lang-name Yopowi ...` (run twice,
    identical output both times):
    ```
    init_db: applied postgres_schema.sql, analytics_schema.sql; pos seeded (12 rows)
    IngestReport lang=yopowi
      lexeme 3015 · sense 4402 · polysemous_hubs 5 · derived_lexemes 347 · derivation 347
      derivation_part 654 · grammar_rule 68 · distinct_gloss_norm 3676
      grammar_rule.affix 34 · collision 28 · orthography 1 · particle 2 · possessive_set 1 · pronoun_set 1 · typology 1
      stale removed: {'lexeme': 0, 'derivation': 0, 'grammar_rule': 0}
      warnings (66): 4 × ambiguous head (strength, hot, eyeball, citizen), 62 × ambiguous base
    ```
  - Q1: khipkhe ˈxipxe v 1 · kult kult v 29. Q2: n 1676/2231, v 789/1395 (4 hubs), adj 336/514 (1 hub) ... 11 rows.
    Q3: VERB.PAST.1SG `#V → ⁿd, else ⁿdi (prefix)`. Q4: lawyer = likulch = law(lik) + DOER; midnight = ye nal = night(ye) + middle(nal).
    All match the schema PDF.
  - `docker compose run --rm --no-deps app pytest -m "unit or db" -q` (built image) → `70 passed, 6 deselected in 1.27s`.

## 2026-10-10 21:30 · Phase 2 · Processing layer built
- Type: build
- What: `app/pipeline/bronze.py` (copy to `data/bronze/<lang>/<date>/`, `manifest.json` with sha256/size/row_count,
  skip unchanged), `silver_snapshot.py` (Silver tables → `data/silver/<lang>/*.parquet` with pyarrow, explicit types for
  nullable ints), `gold_spark.py` (sense_doc via a window over each lexeme's senses; gloss_lookup via join + window rank;
  grammar_snippet via explode + group by + a Python UDF that renders rule text; lexicon_stats), `load_gold.py`
  (Gold Parquet → Postgres `gold` schema, replace per language), `embed.py` (missing/changed only via md5 of embed_text,
  batches, retries, checks the vector dimension against `vector(N)` read from `pg_attribute`), `__main__.py`
  (`python -m app.pipeline run ...` with a stage report), `app/llm/embeddings.py`, `app/grammar_text.py` (shared rule
  renderer: forms shown as `spelling /IPA/`), `app/pipeline/formatting.py`, `db/gold_schema.sql` (applied by init_db).
- Tests first: `tests/test_pipeline.py` + `tests/fakes.py` (FakeEmbedder, FakeLLM). First run →
  collection error (modules missing).

## 2026-10-10 21:30 · Phase 2 · LangChain embeddings vs LM Studio
- Type: problem
- Symptom: `OpenAIEmbeddings(..., check_embedding_ctx_length=True)` (the default) →
  `BadRequestError: Error code: 400 - {'error': "'input' field must be a string or an array of strings"}`.
- Root cause: with the length check on, LangChain tokenizes with tiktoken and sends token-id arrays; LM Studio only
  accepts strings.
- Fix: `check_embedding_ctx_length=False`. Verified: dim 768, first value 0.00693 = same as a raw `/v1/embeddings` call.
- Follow-up for the team: this is the "verify" item from the plan; keep the flag.

## 2026-10-10 21:35 · Phase 2 · Test bug fixed
- Type: problem
- `test_gold_tables_loaded` failed with `psycopg2.errors.AmbiguousColumn: common column name "lexeme_id" appears more than
  once` — my test SQL joined `gold.sense_doc` (which also has lexeme_id) `USING (lexeme_id)`. The test was wrong, not the
  code; fixed the join to `ON x.lexeme_id = d.lexeme_id`. Assertion unchanged.

## 2026-10-10 21:50 · Phase 2 · Spark partitioning finding
- Type: decision
- `frame.repartition("lang_id")` reported 1 partition. The physical plan shows `Exchange SinglePartition` (one language =
  one key). Changed to `repartition(N, "lang_id")` with N = `spark.sql.shuffle.partitions` (8). Result: 8 partitions,
  1 non-empty (all 4,402 rows in `part-00005`), plus an empty `part-00000` Spark writes to hold the schema.
- Follow-up for the team: partitioning by language only pays off with several languages; say so in the Sprint 3 report.

## 2026-10-10 21:55 · Phase 2 · Gate
- Type: gate
- Evidence:
  - `docker compose up ingest` (fresh `gold` tables, real LM Studio embeddings) → exit 0:
    ```
    stage             seconds  details
    bronze               0.01  copied [YopowiDictionary.csv, Yopowi.vulgar] → data/bronze/yopowi/2026-10-10
    silver               0.18  lexeme 3015 · sense 4402 · derivation 347 · grammar_rule 68 · stale removed 0 · 66 warnings
    silver_snapshot      0.11  lang 1 · pos 12 · lexeme 3015 · sense 4402 · derivation 347 · derivation_part 654 · grammar_rule 68
    gold                 6.37  sense_doc 4402 · gloss_lookup 4380 · grammar_snippet 44 · lexicon_stats 25
                               spark 4.2.0, master local[*], UI http://<container>:4040
    load_gold            0.12  same counts
    embed               22.60  text-embedding-nomic-embed-text-v1.5, dim 768, embedded 4402 in 69 batches of 64
    total               29.39
    ```
    (gloss_lookup has 4,380 rows = one row per (gloss_norm, lexeme): 22 lexemes list the same English gloss twice.)
  - Re-run of `ingest` → bronze `copied: [], skipped: [both]`, stale removed 0, embed `embedded: 0`, gold
    `partitions: 8`, per-table seconds sense_doc 0.66 · gloss_lookup 0.38 · grammar_snippet 0.90 · lexicon_stats 0.19, total 7.00 s.
  - `pytest -m live tests/test_pipeline.py` → `2 passed` (embedding dim 768; full live embed 4,402 rows in 22.93 s,
    second run embeds 0).
  - `docker compose run --rm --no-deps app pytest -m "unit or db or spark" -q` (built image) → `93 passed, 7 deselected in 39.68s`.
