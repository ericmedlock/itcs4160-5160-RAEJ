# RAEJ Reference Prototype: Build Plan for Claude Code

**Repo:** `ericmedlock/itcs4160-5160-RAEJ` · **Branch:** `finished_prototype` (started from commit `670ea5a`)
**Owner:** Eric Medlock · **Written:** 2026-10-10
**Executor:** Claude Code, running locally on Eric's Mac with Docker Desktop and LM Studio

---

## 0. READ THIS FIRST: instructions to the AI assistant

You are building a **complete, working reference prototype** of the RAEJ translation system, from data ingestion to the web UI, on the `finished_prototype` branch. The team will rebuild the project themselves later. This prototype exists so they can see **exactly what has to be built and which problems come up**. That makes the **build log (section 10) a primary deliverable**, as important as the code.

Follow these rules for the whole job:

1. **Do not write any code until the preflight gate (section 3) has passed and Eric has replied "go".** First, read this entire document and everything in `docs/prototype/`. Then run every preflight check and reply with exactly one of:
   - `READY TO START`, with the filled-in preflight table, or
   - `NOT READY: need to resolve X, Y, Z before I begin`, with the filled-in table and what Eric must do for each failing item.
   Also list anything in this plan that you believe is wrong, contradictory, or unverifiable on this machine. Do not quietly "fix" the plan; raise it.
2. **Test-driven development is mandatory** (section 4). Write the tests first, watch them fail, implement until they pass. A phase is not done until its gate passes **and the evidence is pasted into the build log**.
3. **Prove it works before handing back.** The final handoff (section 9) requires a clean-from-scratch `docker compose` run, a live end-to-end translation against the real LLM, and recorded evaluation numbers. "It should work" is not acceptable. Show output.
4. **Verify, don't guess.** If you are not sure how a library, LM Studio, Docker Desktop or Spark behaves, test it and record the result. Never invent API behavior.
5. **Stop and ask Eric** before you change the database schema in `docs/prototype/reference/postgres_schema.sql`, add a new service or technology, or diverge from a decision in section 5. Record every divergence in the build log, with the reason.
6. **Commit after each green phase** with a clear message (`phase-N: ...`). Do not push unless Eric asks.
7. **Stack constraints:** the only runtime services are **Postgres 16 + pgvector**, the **Python app** (FastAPI), **LM Studio** and the **OpenAI API**. Do **not** add MongoDB or Ollama. They were removed on purpose.
8. **Language-agnostic code.** Never hard-code "Yopowi" in application logic. The language comes from config or CLI arguments (`--lang-code yopowi`).

---

## 1. Purpose and scope

RAEJ translates between English and a **constructed language (Yopowi)** using only a **dictionary and a grammar**, with no parallel corpus. Pipeline:

```
Source files ─► Bronze (raw) ─► Silver (Postgres, clean) ─► Gold (AI-ready + embeddings)
                                                                    │
User ─► Web UI / API ─► Direction router ─► Parser ─► Retrieval ────┘─► LLM ─► Translation
```

This prototype covers course Sprints 2 to 5:

| Sprint | Theme | What it means here |
|---|---|---|
| 2 | Storage | Postgres schema, ingestion of the dictionary and grammar, demo queries |
| 3 | Processing | Bronze/Silver/Gold layers, a PySpark Gold job, the embedding job |
| 4 | AI | Retrieval (exact match + pgvector), grammar-rule selection, LLM translation, evaluation |
| 5 | Integration | Yopowi→English parser, API, web UI, Docker Compose deployment, system evaluation |

Out of scope: production hardening, authentication, cloud deployment, and the optional agent workflow (only build it if everything else is done and green).

---

## 2. Current repo state (verify during preflight)

As of `670ea5a` on `finished_prototype`:

- **Already done:**
  - MongoDB and Ollama removed from compose, `.env.example`, docs and code.
  - Postgres image is `pgvector/pgvector:pg16`.
  - LLM adapters: `lmstudio_adapter.py` and `openai_adapter.py` exist but are stubs. `client.py` is a working factory for `lmstudio | openai`.
  - `app/nlp/lemmatizer.py` (spaCy `en_core_web_sm`) is **implemented and tested** (`tests/test_lemmatizer.py`).
- **Stubs** (`NotImplementedError` or `pass # TODO`):
  - `app/ingestion/*`, `app/services/*`, `app/controller/*`, `app/web/routes.py`
  - `db/init_db.py`
  - `evaluation/*`
  - `tests/test_ingestion.py`, `test_services.py`, `test_controller.py`
- **Old schema:** `db/postgres_schema.sql` is the obsolete 3-table placeholder. Replace it with `docs/prototype/reference/postgres_schema.sql`.
- **Docker:** `app/Dockerfile` uses `python:3.14-slim` and installs no Java. `requirements.txt` has no pyspark, pandas or pyarrow.
- **Test data:** `evaluation/test_sentences/gold_standard.json` is an empty placeholder.
- **Source data** in `data/conlang/`: `YopowiDictionary.csv`, `Yopowi.vulgar`, `YopowiFull.html`, `YopowiGrammar.html`.

---

## 3. Preflight gate (run all checks, then report READY / NOT READY)

Run each check and record the **actual output**. Do not assume.

| # | Check | How to verify | Pass condition |
|---|---|---|---|
| P1 | Git state | `git branch --show-current`; `git status --short`; `git fetch && git status -sb` | On `finished_prototype`, clean, not behind origin |
| P2 | Docker running | `docker info`; `docker compose version` | Daemon reachable; Compose v2 |
| P3 | CPU architecture | `uname -m`; `docker info --format '{{.Architecture}}'` | Record it (likely arm64). Every image used must support it (P10). |
| P4 | Ports free | `lsof -iTCP:5432 -sTCP:LISTEN`; `lsof -iTCP:8000 -sTCP:LISTEN` | Free, or plan to remap (a local Postgres on 5432 is a common conflict) |
| P5 | LM Studio chat model | `curl -s $LMSTUDIO_BASE_URL/models` (take the URL from `.env`) | Lists the chat model. `.env` currently says `openai/gpt-oss-20b`. Confirm it is loaded. |
| P6 | Chat completion works | POST `/chat/completions` with a trivial prompt | Returns text. **Record whether the response contains reasoning text, or a separate reasoning field.** gpt-oss is a reasoning model, and the app must extract only the final answer. |
| P7 | Embedding model works | POST `/embeddings` with input "eat" using the embedding model id | Returns a vector. **Record its dimension N.** The schema placeholder is `vector(768)` (nomic-embed-text-v1.5 is 768). If N ≠ 768, report it; the schema must change before Phase 1. |
| P8 | Docker → LM Studio | `docker run --rm curlimages/curl -s http://host.docker.internal:1234/v1/models` | Returns models. If not, LM Studio may need "Serve on Local Network" enabled. Report what fixed it. |
| P9 | Context window | Read the loaded model's context length in LM Studio | Record it. Prompts must fit (target ≤ 4K tokens). |
| P10 | Images available for this architecture | `docker pull pgvector/pgvector:pg16`; `docker pull python:3.12-slim` | Both pull for this architecture |
| P11 | Java in the app image | Build a scratch image `FROM python:3.12-slim` with `apt-get install -y openjdk-17-jre-headless`, then run `java -version` | Installs and runs. Record the Java version. |
| P12 | Python packages install | In that scratch image: `pip install pyspark pandas pyarrow spacy` and `python -m spacy download en_core_web_sm` | All install. Record versions. |
| P13 | Source data intact | Count CSV data rows (3,015 expected, UTF-8 with BOM); parse `Yopowi.vulgar` as JSON; check it has the keys `grammarEditor`, `derivationalAffixes`, `spellingRules`, `derivedWords` | All true |
| P14 | Disk space | `docker system df`; free disk space | At least 10 GB free |
| P15 | Existing tests | Local venv: `pytest tests/test_lemmatizer.py` | Pass. If spaCy won't install on the host Python, record it; tests can run inside the container instead. |
| P16 | OpenAI fallback (optional) | Is `OPENAI_API_KEY` set? (Do not print it.) | Note yes or no. Not required. |

**Report format:**

```
PREFLIGHT RESULT: READY TO START | NOT READY
| # | Check | Result (actual output summary) | Pass? |
...
Blocking items and what Eric must do:
Plan issues found (contradictions / unverifiable assumptions):
```

---

## 4. Test-driven development rules (mandatory)

- **Red → Green → Refactor**, for every unit of work:
  1. Write or extend the tests that describe the behavior (they come straight from the acceptance criteria in this plan).
  2. Run them and **confirm they fail for the right reason**.
  3. Implement the minimum code to pass.
  4. Refactor, then re-run.
- **Test layers** (pytest markers in `pytest.ini`):
  - `unit`: pure functions, no I/O (parsers, splitters, scoring, prompt building, affix analysis).
  - `db`: needs Postgres. Run against the real pgvector container, not SQLite and not mocks.
  - `spark`: needs Java + PySpark (run inside the app container).
  - `live`: calls the real LM Studio. **These must be run before handback**, and their output recorded in the build log.
  - `e2e`: runs against the stack started by `docker compose up`.
- **LLM in unit tests:** use a small fake `LLMClient` test double (it lives under `tests/`, **not** as a selectable provider) that returns canned responses, so prompt building, parsing and the error paths are tested deterministically. The **real** behavior is proven by the `live` tests.
- **Do not mock the code under test.** Do not mock Postgres in `db` tests. Do not weaken or delete a failing test to get green. If a test is wrong, explain why in the build log, then fix it.
- **Phase gate:** a phase is complete only when `pytest -m "<that phase's markers>"` **and every earlier phase's tests** are green, and the gate commands for the phase have been run with their output pasted into `BUILD_LOG.md`.
- Run tests **inside the app container** (`docker compose run --rm app pytest ...`) whenever the host Python environment differs, so results match the deployed environment.

---

## 5. Locked decisions (do not change without asking Eric)

| Area | Decision |
|---|---|
| Naming | Language table is `lang`; foreign keys are `lang_id`. (`LANGUAGE` is a reserved word in standard SQL; Postgres allows it, but the team chose `lang`.) |
| Database | One Postgres 16 + pgvector instance. Relational lexicon + JSONB grammar (`grammar_rule`) + vectors (`sense_embedding`). Schema = `docs/prototype/reference/postgres_schema.sql`; optional analytics star schema = `reference/analytics_schema.sql` (include it; Phase 3 writes eval results there). |
| Embeddings | One vector **per sense**, never per word. Embedding text = `"<pos label>: <gloss> (<up to 3 sibling glosses>)"`. |
| Retrieval | Exact match on `gloss_norm` first; pgvector only for words not in the dictionary. Score per lexeme with **MAX**, never sum. Tie-break with **lower `sense_count`** (more specific word wins). Hub words (≥10 senses, e.g. `kult` with 29): show the LLM only the matched sense plus "(also: …, +N more)". |
| Grammar handling | **The LLM applies the grammar** (the rules go in the prompt). A deterministic rule engine is a fallback, only if evaluation proves the LLM insufficient. Record the evidence if you build it. |
| Python | **3.12** in the Docker image (3.14 is too new for pyspark/spaCy wheels; confirm in P12). |
| Spark | PySpark in **local mode inside the app container** is the default and the tested path. An optional `spark` compose profile (`spark-master` + `spark-worker`) may be added, but is not required to pass. |
| Medallion handoff | Bronze = raw files on disk; Silver = Postgres tables plus a Parquet snapshot; Gold = Parquet written by Spark, then loaded into a Postgres `gold` schema. Spark reads and writes Parquet (no JDBC jar needed). |
| LLM providers | `lmstudio` (default) and `openai` only, both via `langchain_openai.ChatOpenAI` / `OpenAIEmbeddings` (LM Studio exposes an OpenAI-compatible API). Chat model: `openai/gpt-oss-20b` (from `.env`). Embedding model: whatever P7 confirms. |
| Evaluation | **Round-trip with fuzzy matching** (section 8.6) is the primary metric, plus a Yopowi word-validity check and the E1/E2/retrieval metrics. |
| Deployment | `docker compose up` starts Postgres, runs a one-shot `ingest` service (init database + full pipeline), then starts `app`. LM Studio stays on the host and is reached at `http://host.docker.internal:1234/v1`. |

---

## 6. Data facts and known pitfalls (verified against the real files)

All verified on 2026-10-10 with a prototype loader. Use them as **test expectations**.

**Expected counts:** lexemes 3,015 · senses **4,402** · polysemous hubs 5 (kult 29, gegch 14, go 13, cho 10, ik 10) · derived lexemes 347 · derivations 347 · derivation parts 654 (406 base, 248 affix) · grammar rules 68 (affix 34, particle 2, pronoun_set 1, possessive_set 1, orthography 1, typology 1, collision 28) · distinct `gloss_norm` 3,676.

**Pitfalls:**

1. **The CSV has a UTF-8 BOM.** Use `encoding="utf-8-sig"`.
2. **Split senses on `;` only outside parentheses.** 13 rows have `;` inside parentheses (`station (railroad; bus)`). A naive split gives 4,416 senses and 14 broken ones.
3. **Never deduplicate by spelling.** 67 spellings are homographs, and 10 pairs even share spelling + POS + IPA (`i` = "them" and "which"). The row key is a SHA-1 hash of the raw row.
4. **`derivedWords` has 3 duplicate lines and 3 conflicting recipes.** Pick the recipe whose base and affix both appear in the word's IPA: recently → `late-ADVERB`, spelling → `spell-PRODUCT.OF`, logical → `logic-RELATING.TO`.
5. **Affix/word collisions: 28 of them.** Affix forms that are also real words (`ᵐba` future = `mba` "should"; `ʧa-` present 1SG = `cha` "nine"). The Yopowi→English parser must flag these as ambiguous rather than guess.
6. **Affix conditions apply to IPA, not spelling.** `#V` = the stem starts with a vowel; `V#` = it ends with a vowel. Affixes in the grammar are IPA (`ⁿdi-`). **The LLM writes spelling**, so at load time the grammar registry must also store each affix's *spelled* form (apply the 7 ordered orthography rules: j>y, ⁿd>nd, ᵑg>ng, ᵐb>mb, ʧ>ch, ʦ>ts, x>kh). Give the LLM both forms.
7. **Spelling ambiguity:** 57 words spell `kh`, `nd`, `ng`, `mb`, `ts`, `ch` as literal letter sequences rather than as the single sounds above. Yopowi→English lookup should try spelling first and treat the IPA as the source of truth.
8. **59 dictionary entries contain spaces** (`ye nal` = midnight). The Yopowi tokenizer must match the longest entry first.
9. **Ignore `POSmorphology`** in the `.vulgar` file. Its own flag says it's disabled (`POSmorphologyCheck = "false"`).
10. **Grammar gaps:** affix stacking order is not documented, possessive placement is ambiguous, and `some`, `these` and `those` have no dictionary entry. The LLM decides; log these as known limitations.
11. **gpt-oss-20b is a reasoning model.** Verify in P6 how LM Studio returns its output, and make sure only the final answer reaches the user. Keep reasoning effort low if LM Studio exposes that setting.
12. **Inside Docker, `localhost` means the container itself.** Use `host.docker.internal` for LM Studio (P8).
13. **The embedding dimension must match `vector(N)`**, or inserts fail (P7).

---

## 7. Reference material (in `docs/prototype/`)

| File | What it is |
|---|---|
| `INGESTION_SPEC.txt` | **Authoritative** parsing and loading rules for Phase 1: the exact rule-key naming, the JSONB document shapes, recipe parsing, conflict resolution, acceptance checks |
| `reference/postgres_schema.sql` | Core schema DDL (validated on Postgres 16 + pgvector) |
| `reference/analytics_schema.sql` | Optional star schema (`fact_translation` + dimensions) |
| `reference/proto_load.py` | **Reference only, not production code.** A throwaway loader that produced the expected counts. Its paths and connection are hard-coded. Read it to understand the logic; write the real code test-first. |
| `reference/RAEJ_Schema_Proposal.pdf` | Design rationale for every table and decision |
| `reference/RAEJ_ERD.drawio` | ERD (open in diagrams.net) |

---

## 8. Build phases (each ends in a gate)

### Phase 0: Environment and project skeleton
**Build:**
- `app/Dockerfile`: `python:3.12-slim`, `openjdk-17-jre-headless` (or whatever P11 proved), `curl`; install requirements; `python -m spacy download en_core_web_sm`; set `JAVA_HOME`.
- `requirements.txt`: add `pyspark`, `pandas`, `pyarrow`, `rapidfuzz`, `httpx`; keep the existing packages; drop unused ones (e.g. `langchain-community` if it ends up unused; record that).
- Make `pyproject.toml` and `requirements.txt` agree (pick one source of truth; record which).
- `docker-compose.yml`:
  - `postgres`: healthcheck; named volume.
  - `ingest`: one-shot; `depends_on: postgres: service_healthy`; runs `python -m db.init_db && python -m app.pipeline run --lang-code yopowi ...`.
  - `app`: `depends_on: ingest: service_completed_successfully`; port 8000; `LMSTUDIO_BASE_URL=http://host.docker.internal:1234/v1`; `extra_hosts: host.docker.internal:host-gateway`.
  - Optional `spark` profile.
- `.env.example`: add `EMBEDDING_PROVIDER`, `LMSTUDIO_EMBED_MODEL`, `OPENAI_EMBED_MODEL`, `EMBEDDING_DIM`, `SPARK_MASTER` (default `local[*]`), `DATA_DIR`.
- `setup.sh`: note that Docker Desktop provides everything; Java is only needed to run Spark outside Docker.
- `pytest.ini` with the markers from section 4; `tests/conftest.py` with a Postgres fixture (it creates a fresh test database per session and applies the schema).

**Tests first:** a smoke test that the container imports `pyspark`, `spacy`, `langchain_openai` and `psycopg2`, and that `java -version` succeeds.

**Gate:**
- `docker compose build` succeeds.
- `docker compose run --rm app pytest -m unit` passes, including the existing lemmatizer tests.
- `docker compose up postgres` reports healthy, and `CREATE EXTENSION vector` works.

### Phase 1: Storage and ingestion (Sprint 2)
**Build** exactly per `INGESTION_SPEC.txt`:
- `db/postgres_schema.sql` (replace) + `db/analytics_schema.sql`; `db/init_db.py` applies both and seeds `pos`.
- `app/ingestion/parse_dictionary.py`: `split_senses`, `normalize_gloss`, `parse_dictionary_source`, `parse_derivations`. Parsers are pure functions.
- `app/ingestion/parse_grammar.py`: Quill-delta flattening, table interpretation, `parse_allomorphs`, derivational affixes, orthography, typology, `compute_collisions`.
- `app/ingestion/load.py`: idempotent upserts and stale-row deletes, one transaction per language.
- `app/ingestion/run_ingestion.py`: CLI; prints an IngestReport (counts + warnings).
- `app/models/schemas.py`: `LexemeRecord`, `SenseRecord`, `DerivationRecord`, `GrammarRuleRecord`; rename `language` → `lang` throughout.
- `db/queries.sql`: Q1–Q4 from the spec.

**Tests first:**
- `unit`: every edge case in spec sections 5.3, 5.4, 6.3, 6.5, 7.1 and 7.3.
- `db`: the counts in section 6; idempotency (ingest twice → identical counts, zero errors); spot checks (kult = 29 senses; `station (railroad; bus)` is one sense; "eat" → khipkhe before kult; `VERB.PAST.1SG` allomorphs; lawyer = law + DOER; recently = late-ADVERB; `COLLISION.ᵐba` exists); Q1–Q4 run and return rows.

**Gate:** all of the above green in the container; paste the IngestReport into the build log.

### Phase 2: Processing layer, Bronze/Silver/Gold (Sprint 3)
**Build:**
- `app/pipeline/bronze.py`:
  - Copies source files to `data/bronze/<lang>/<YYYY-MM-DD>/`.
  - Writes `manifest.json` (file, sha256, size, row count).
  - Skips files whose checksums are unchanged.
- **Silver:** reuse the Phase 1 loader, reading from Bronze. `app/pipeline/silver_snapshot.py` exports the Silver tables to `data/silver/<lang>/*.parquet` (pandas + pyarrow).
- `app/pipeline/gold_spark.py` (PySpark, `SPARK_MASTER`, default `local[*]`) reads the Silver Parquet and writes `data/gold/<lang>/`:
  - `sense_doc`: `sense_id`, `embed_text`. Build sibling glosses with a **window function** over `lexeme_id` ordered by `sense_order`, keeping at most 3 siblings.
  - `gloss_lookup`: `gloss_norm` → ranked candidates. A **join** of sense and lexeme, ranked by `sense_count` then `lexeme_id`, with a `rank` column.
  - `grammar_snippet`: concept tag → compact rule text (explode `concept_tags`, group by tag). Include both the IPA and the spelled forms of affixes.
  - `lexicon_stats`: aggregates by POS and polysemy bucket.
  - **Repartition by `lang_id`**, and record the partition count and timings for the report.
- `app/pipeline/load_gold.py`: loads the Gold Parquet into the Postgres `gold` schema (idempotent replace).
- `app/pipeline/embed.py`:
  - Batch-embeds `gold.sense_doc.embed_text` into `sense_embedding` (model id recorded).
  - Only embeds missing or changed rows (compare a hash of `embed_text`).
  - Respects batch size and retries.
- `app/pipeline/__main__.py`: `python -m app.pipeline run --lang-code yopowi --lang-name Yopowi --dictionary ... --vulgar ...` runs Bronze → Silver → snapshot → Gold → load_gold → embed, and prints a stage report with timings.

**Tests first:**
- `unit`: the manifest/checksum skip logic; `embed_text` formatting.
- `spark`: a tiny fixture DataFrame → expected `embed_text` and rank order (kult must rank below khipkhe for "eat").
- `db`: gold table counts (`sense_doc` = 4,402 rows); embed job idempotency (run twice → no new rows).
- `live`: embedding one string returns dimension N; the full embed run fills `sense_embedding` with 4,402 rows.

**Gate:** all green; the full pipeline runs inside the `ingest` service; paste the stage timings and the Spark UI or log evidence into the build log.

### Phase 3: AI layer (Sprint 4)
**Build:**
- `app/registry.py`:
  - `LanguageRegistry` with `LexiconRegistry` (`by_gloss`, `by_spelling`, `by_ipa`, multi-word entries, stems) and `GrammarRegistry` (rules, `by_tag`, `by_form` with IPA and spelled forms, collisions, `render_prompt(tags)`).
  - Loaded once in the FastAPI `lifespan`.
  - **Refuse to start** if the counts are zero or don't match the last ingest report.
- `app/services/dictionary_service.py`, `vector_service.py`, `grammar_service.py` read from the registry and pgvector.
  - Vector query = the HNSW-friendly pattern: an inner `ORDER BY embedding <=> q LIMIT 50`, then MAX per lexeme. See `RAEJ_Schema_Proposal.pdf` Q5.
- `app/controller/english_parser.py`:
  - Uses the existing `LemmaNormalizer`.
  - Maps spaCy features to concept tags: `Tense=Past` → past; `Person`/`Number` → agreement tag; `will` → VERB.FUTURE; `be` + VBG → VERB.PROGRESSIVE; `have` + VBN → VERB.PERFECT; passive auxiliary → VERB.PASSIVE; sentence ends with `?` → VERB.QUESTION; imperative → VERB.IMPERATIVE; plural noun → NOUN.PLURAL; `'s` / possessive pronoun → possessive rules; JJR/JJS → ADJ.COMPARATIVE/SUPERLATIVE; pronouns → PRON.SET.
  - Always include TYPOLOGY and ORTHOGRAPHY.
- **Retrieval:**
  - For each content lemma: exact `gloss_norm` match → ranked candidates (with the hub trimming).
  - On a miss: vector search above a similarity threshold (record the chosen threshold and why).
  - Still a miss: `fallback.handle_no_match` marks the word as out-of-vocabulary (OOV). Do not fail the request; pass the OOV list to the LLM and the UI.
- **LLM adapters** (`lmstudio_adapter.py`, `openai_adapter.py`): `generate()` via `ChatOpenAI`, `embed()` via `OpenAIEmbeddings` (LM Studio needs `check_embedding_ctx_length=False` or the equivalent; **verify**); timeout, retries, final-answer extraction (pitfall 11).
- `app/controller/translator.py`: a LangChain `ChatPromptTemplate`. The system prompt contains the translation rules plus the rendered grammar snippets. The user content contains the source text, the retrieved entries (spelling, POS, matched gloss, qualifier) and the OOV list. Ask for **JSON output** `{"translation": "...", "notes": "..."}` and parse it defensively (on a failure, retry once with a repair prompt).
- **Evaluation** (`evaluation/`), section 8.6.

**Tests first:**
- `unit` (fake LLM):
  - tag mapping for about 15 sentences
  - prompt contains the right entries and rules
  - hub trimming
  - OOV path
  - JSON repair path
  - adapter final-answer extraction on recorded real responses captured in P6
- `db`: retrieval returns khipkhe before kult for "eat"; vector fallback returns a result for an OOV probe (e.g. "devour"), with the threshold documented.
- `live`: translate 5 sentences, and each returns a non-empty translation containing only valid Yopowi tokens (validity ≥ 0.8; record the actual number).

**Gate:** all green; the full evaluation run's results are saved (section 8.6) and pasted into the build log.

### Phase 4: Integration, API, UI and deployment (Sprint 5)
**Build:**
- `app/controller/foreign_parser.py` (Yopowi → English):
  - Longest-match tokenizer over multi-word entries.
  - Each token: exact spelling lookup; else affix analysis with the GrammarRegistry `by_form` (strip prefixes/suffixes, check that the stem is in the lexicon, try both allomorphs).
  - Return **all** analyses, with collisions flagged; the LLM picks among them with the grammar context.
- `app/controller/router.py`: the direction dispatch; the `round_trip` flag runs forward, then back.
- **API:**
  - `POST /api/translate` (JSON in/out: translation, back_translation, retrieved entries, rules used, OOV list, analyses, latency_ms, model).
  - `GET /health`: DB, registry counts, LLM reachability, each reported separately.
  - FastAPI `/docs` serves as the API documentation.
- **UI** (`app/web/`):
  - Form: text, source/target language from the config, round-trip toggle.
  - Result page: the translation; an expandable "how we got this" panel listing the dictionary entries, grammar rules and OOV words; the round-trip score when enabled.
  - Error states: empty input, LLM down, all words OOV.
- **Logging:** every request writes a `fact_translation` row (star schema).
- `README.md`: a zero-to-running runbook (prerequisites, LM Studio models and settings, `docker compose up`, what each service does, how to run the tests and the evals). Update `architecture.md` to the as-built design.

**Tests first:**
- `unit`: foreign parser analyses (multi-word, prefix, suffix, collision flagged, unknown word), with fixtures built from real entries (e.g. a past-1SG form built from a real verb, using the spelled affix).
- `db`: router round trip with the fake LLM.
- `e2e` (against `docker compose up`):
  - `/health` all green
  - `POST /api/translate` EN→YO and YO→EN return 200 with non-empty output
  - the UI form submits and renders (use `httpx`; Playwright optional)
  - an empty input returns a friendly error
  - stopping LM Studio → `/health` shows the LLM down and `/api/translate` returns a clear error rather than a 500 stack trace (do this once manually; record it)

**Gate:** all tests green from a **fresh** stack (section 9).

### Phase 5: Documentation
Write `docs/prototype/BUILD_REPORT.md` (section 10.2), and finish `BUILD_LOG.md`.

---

### 8.6 Evaluation specification

Reference sentences, `evaluation/test_sentences/reference_sentences.json`:
- **40 English sentences** written to cover the grammar: present/past × all 6 persons, future (`will`), progressive, perfect, passive, imperative, question, plural nouns, possessives, comparative/superlative, adjective after noun, a postposition phrase, a sentence with an OOV word, a sentence that triggers a hub word (eat/take/understand).
- Use mostly dictionary-covered vocabulary.
- Each entry: `id`, `english`, `features` (list of concept tags), `notes`.
- Mark the file `"status": "draft - team review required"`.

Metrics (script: `evaluation/run_eval.py --provider lmstudio --tag <run-name>`):

| ID | Metric | Definition |
|---|---|---|
| RT | **Round-trip fuzzy score** (primary) | English → Yopowi → English. Normalize both (lowercase, lemmatize with spaCy, drop punctuation and articles). Score = `rapidfuzz.fuzz.token_sort_ratio / 100`. Also report a lemma-set F1. **Pass threshold 0.80** (configurable). Report the mean, median, pass rate and per-sentence scores. |
| YV | **Yopowi validity rate** | Share of tokens in the forward output that are a dictionary spelling, a multi-word entry, or a stem plus a valid affix analysis. This catches invented words that round-trip consistency alone misses. |
| E1 | **Retrieval ablation** | RT and YV with retrieval on vs off (the LLM gets the grammar only, no dictionary entries). |
| E2 | **Dictionary word accuracy** | 200 sampled single-sense nouns/verbs (fixed seed): translate the bare English gloss; correct if the output equals that lexeme's spelling (or any lexeme sharing that gloss). |
| R@5 | **Retrieval recall** | For 30 hand-listed OOV synonym probes (devour→eat, purchase→buy, …; mark the list as draft), the expected lexeme appears in the vector top-5. |
| LAT | **Latency** | p50/p95 end-to-end per request, plus a per-stage breakdown (parse, retrieve, LLM). |

Write the results to `evaluation/results/<tag>.json` and to `fact_translation`. Paste the summary table into the build log.

---

## 9. Final handoff gate: prove it works

Run this in order, from a clean state, and paste the output into the build log:

1. `docker compose down -v` (wipes the database volume).
2. `docker compose up -d --build` → `ingest` exits 0 → `app` healthy.
3. `curl -s localhost:8000/health` → everything green.
4. `docker compose run --rm app pytest -m "unit or db or spark"` → all green (paste the summary line).
5. `docker compose run --rm app pytest -m "live or e2e"` → all green (paste the summary line).
6. `docker compose run --rm app python -m evaluation.run_eval --provider lmstudio --tag final` → paste the metrics table.
7. Three live demo requests via the API (EN→YO, YO→EN, round trip), with full JSON responses pasted.
8. A screenshot of the UI showing a translation with the "how we got this" panel open, saved to `docs/prototype/screenshots/`.
9. `git log --oneline` for the branch.

Only then report back to Eric with:
- `PROTOTYPE COMPLETE`
- the metrics table
- the known limitations
- links to `BUILD_REPORT.md` and `BUILD_LOG.md`

If any step fails and cannot be fixed, report `PROTOTYPE INCOMPLETE: <step> failed`, with the evidence and what you tried.

---

## 10. Documentation deliverables

### 10.1 `docs/prototype/BUILD_LOG.md`: append-only, written as you go

One entry per significant event:

```
## <YYYY-MM-DD HH:MM> · Phase <n> · <short title>
- Type: build | problem | decision | divergence | gate
- What: ...
- Problem / symptom (exact error text if any): ...
- Root cause: ...
- Fix / workaround: ...
- Architecture or tool change (and why): ...
- Evidence (command + trimmed output): ...
- Follow-up for the team: ...
```

### 10.2 `docs/prototype/BUILD_REPORT.md`: the final narrative for the team
1. Summary: what was built, final metrics, what works and what doesn't.
2. Start-to-finish build sequence: per phase, what was built, in which files, in what order, and why that order.
3. **Problems encountered and how they were solved.** A table: problem · symptom · root cause · fix · time cost · advice for the team.
4. **Architecture and tool changes made during the build**, compared with the original plan, each with its reason.
5. As-built architecture diagram (Mermaid) and request flow.
6. Test inventory: counts per marker, what each suite proves, coverage gaps.
7. Evaluation results and an honest analysis: where round trip misleads, validity failures, the hub-word behavior, collision cases.
8. Known limitations and the open grammar questions.
9. **Recommendations for the team's rebuild**: what to keep, what to simplify, the traps to avoid, and an estimated effort per sprint.
10. Runbook (copy from the README).

---

## 11. Suggested working order (for one long session or several)

Preflight → wait for Eric's "go" → Phase 0 → 1 → 2 → 3 → 4 → final gate → Phase 5 docs.
After each gate: commit, update `BUILD_LOG.md`, and post a 3-line status (phase, tests green count, next step). If a session ends partway, the first thing the next session does is read `BUILD_LOG.md` and re-run the current phase's tests before continuing.
