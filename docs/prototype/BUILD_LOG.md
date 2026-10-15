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

## 2026-10-10 22:40 · Phase 3 · AI layer built
- Type: build
- What: `app/registry.py` (LanguageRegistry = LexiconRegistry [by_gloss, by_spelling, by_ipa, multiword, stems] +
  GrammarRegistry [rules, by_tag, by_form with IPA *and* spelled forms, collisions, rules_for(tag_groups),
  render_prompt]; refuses to start if empty or if counts differ from `lang.source_meta.counts`, which ingestion now
  writes), `app/controller/english_parser.py` (spaCy → lookup items + concept-tag groups), `retrieval.py` (exact →
  vector → OOV, hub trimming), `fallback.py` (OOVWord), `translator.py` (ChatPromptTemplate, JSON reply, one repair
  retry), `foreign_parser.py` + `router.py` (moved up from Phase 4, see below), `app/services/*` (read the registry;
  vector_service = Q5 pattern), `app/llm/*` (base with LLMUnavailableError, reasoning.py, LM Studio + OpenAI adapters),
  `app/analytics.py` (fact_translation rows), `evaluation/*` (metrics, validity, round_trip, retrieval_toggle,
  held_out_accuracy, recall, run_eval) + `reference_sentences.json` (40, draft) + `oov_probes.json` (30, draft).
- Tests first: test_registry, test_llm, test_controller, test_services, test_evaluation. First run → 5 collection
  errors (modules missing). Unit tests use `tests/fakes.py` (FakeLLM) and a registry built from the real files.

## 2026-10-10 22:40 · Phase 3 · Divergence: foreign parser and router built in Phase 3
- Type: divergence
- Why: the Phase 3 gate needs the round-trip evaluation, and round trip needs Yopowi → English. Building a throwaway
  back-translator first would have been wasted work. Phase 4 keeps the API, UI, logging and e2e tests.

## 2026-10-10 22:40 · Phase 3 · Design: concept-tag groups
- Type: decision
- The English parser emits tag *groups* (e.g. `["verb","past","1sg","agreement"]`), and a grammar rule is selected only
  when all its tags sit inside one group. A flat tag set would pull in VERB.PAST.2SG for any sentence mixing past
  and 2sg. Agreement for future/progressive/perfect uses the present paradigm (the grammar does not say; LLM decides).

## 2026-10-10 22:45 · Phase 3 · LM Studio / LangChain behaviour verified
- Type: decision
- `ChatOpenAI(..., reasoning_effort="low")` against LM Studio sends to `/v1/chat/completions` (not the Responses API),
  and `AIMessage.content` holds only the final answer; the `reasoning` field is dropped. Proven with the recorded P6
  responses through `httpx.MockTransport` (tests/fixtures/lmstudio_chat_p6*.json) and live (`pong`).
- `extract_final_answer` still strips `<think>` blocks and Harmony `<|channel|>final<|message|>` in case a model or
  server setting inlines reasoning.

## 2026-10-10 22:50 · Phase 3 · Problem: noisy Yopowi analyses
- Type: problem
- Symptom: `ndikult` got 3 readings including VERB.PAST.1SG + VERB.PRESENT.1PL (two agreement prefixes); `nong`
  ('apple') got `ong` + ADJ.SUPERLATIVE although `ong` is a noun.
- Fix (test first): at most one agreement affix per word; a verb/noun/adj affix must match the stem's POS (outer
  affixes too, unless a DER.* affix is inside); the outer affix's #V/V# condition is checked on the spelled
  intermediate stem; deeper stacks are dropped when a reading with fewer affixes exists. Result: `ndikult` = kult +
  VERB.PAST.1SG; `ndatsegegch` = gegch + VERB.QUESTION + VERB.PRESENT.2SG; `nong` = apple only.

## 2026-10-10 22:55 · Phase 3 · Vector threshold and embedding prefixes (measured)
- Type: decision
- Probe `devour` → top hit `khitutsne` 'devastate' 0.844 (surface similarity), not 'eat'.
- Tried nomic task prefixes (`search_query:` / `search_document:`) and `clustering:` on a 10-doc set: devour still
  ranks 'devastate' first in all variants; no-prefix gives the best margins on 4/5 probes. Kept no prefixes.
- Measured on the full index: 30 OOV synonym probes → R@5 29/30 (only devour misses); correct-match similarity
  min 0.740, median 0.850. 10 words with no Yopowi equivalent (xylophone, quantum, espresso, tuxedo, browse, ...) →
  top similarity 0.749–0.799 (and often a near-meaning: espresso→coffee, tuxedo→suit).
- Threshold set to **0.80**: rejects all 10 negatives, keeps 22/29 correct matches; below it the word stays OOV and
  the LLM keeps the English in [brackets]. A wrong meaning is worse than an honest unknown.
- Test change (explained): my live test asserted devour's top-5 contains khipkhe/kult. The plan only requires "a
  result above a documented threshold"; the evidence shows the model can't do devour→eat. The test now checks the plan
  requirement for devour, plus `hound` → `nohisu` (dog) top-1 for meaning.
- Plan issue: the plan's probe example `purchase→buy` is not OOV ('purchase' is a gloss of `lub`).

## 2026-10-10 23:00 · Phase 3 · Problem: hyphenated affixes from the LLM
- Type: problem
- Symptom (live): gpt-oss writes `cha-khipkhe`, `otna-nong`; the tokenizer split them and validity dropped.
- Fix (test first): letters joined by hyphens form one token with the hyphens removed (no dictionary spelling has a
  hyphen); prompt rule 3 now says "no hyphen or space". The model still hyphenates sometimes; the parser copes.

## 2026-10-10 23:05 · Phase 3 · Finding: round trip misleads when retrieval is off
- Type: decision
- Smoke run (3 sentences): retrieval off → forward `lus [drink] [water]`, back "You drink water.", RT 1.0 but YV 0.33.
  The LLM leaves English in brackets and the back translation just reads it. Added `english_leak` (share of forward
  outputs with bracketed English) to the E1 report so this is visible next to RT and YV.

## 2026-10-10 23:55 · Phase 3 · Dependencies trimmed
- Type: decision
- Removed from requirements.txt (not imported anywhere): `langchain` (meta package), `langchain-community`,
  `langchain-postgres` (only the obsolete embed stub used it; we own `sense_embedding` instead of LangChain's PGVector
  tables), `scikit-learn`, `requests`. `langchain-openai` brings `langchain-core`.
- Deleted `app/ingestion/embed_and_index.py` (replaced by `app/pipeline/embed.py`) and the empty
  `evaluation/test_sentences/gold_standard.json` (replaced by `reference_sentences.json`).
- Re-ran everything on the rebuilt image: `193 passed` (unit/db/spark) and `5 passed` (live).

## 2026-10-11 00:00 · Phase 3 · Gate
- Type: gate
- Evidence:
  - `docker compose run --rm --no-deps app python -m evaluation.run_eval --provider lmstudio --tag phase3` →
    `evaluation/results/phase3.json` (415.8 s; 40 sentences × on/off round trips + 200 E2 words + 30 probes):

    | ID | Metric | Result |
    |---|---|---|
    | RT | Round-trip fuzzy score (retrieval on) | mean 0.911 · median 1.000 · pass rate 80% (≥0.8) · n=40 |
    | RT-F1 | Lemma-set F1 (retrieval on) | mean 0.894 |
    | YV | Yopowi validity rate (retrieval on) | mean 0.983 |
    | E1 | Retrieval on vs off | RT 0.911 vs 0.917 (Δ -0.006) · YV 0.983 vs 0.344 (Δ +0.639) · English left in [brackets] 2% vs 98% |
    | E2 | Dictionary word accuracy | 184/200 = 92.0% (seed 4160) |
    | R@5 | Retrieval recall, OOV probes | 29/30 = 96.7% |
    | LAT | End-to-end round trip | p50 3100 ms · p95 4881 ms · parse p50 2 ms · retrieve p50 0 ms · llm p50 1442 ms · back p50 1375 ms |

  - The 8 round trips below 0.80 (retrieval on), with the cause:
    - s06 "They carry the fish." → `ho nakhild golch` → "They bring meat." (golch = fish *and* meat; back step picked meat)
    - s09 "He saw the dog." → `wu hegch nohisu` → "He is a dog document." (LLM dropped the stem's `ge`: should be
      he-+gegch; `hegch` still parses by accident, so YV counted it valid)
    - s13 "I will eat fish." → `kid mba khipkhe golch` → "I should eat meat." (the mba future/'should' collision)
    - s24 "Did they eat the fish?" → back "Did they eat meat?" (fish/meat again)
    - s28 "The child's book is big." → `we-netsisk ge-wa mbani` → "Wenetsisk is big." (possessive placement undocumented)
    - s30 "This mountain is the tallest." → "...the highest." (synonym; fuzzy score 0.76)
    - s35 "The dog devours the bread." → `gekhitutsne` = devastate (vector-match limitation, logged earlier)
    - s38 "They take the fish." → "They get meat."
  - E1: with retrieval off the round-trip score is just as high (0.917) because 98% of forward outputs keep English in
    brackets and the back step reads them. YV (0.34) and the leak rate expose it. This is the "where round trip
    misleads" case for the report.
  - Tests: `pytest -m "unit or db or spark"` → `193 passed`; `pytest -m live` → `5 passed` (live: 5 sentences, mean
    validity 0.91 before the hyphen fix).
- Follow-up for the team: polysemous words (golch fish/meat) need the back translation to see the forward
  sentence's intended sense, or the evaluation to accept any sense of the same lexeme.

### Phase 4: LLM-down check (manual, done once, 2026-10-11)

Eric stopped LM Studio; the stack stayed up.

- `GET /health` → **HTTP 503**, `"status":"degraded"`; database, registry and embeddings `ok:true`; `llm` `ok:false` (`ConnectError: [Errno 101] Network is unreachable`).
- `POST /api/translate` → **HTTP 503**, JSON body: `{"error":"The language model is not available right now. LM Studio is not reachable at http://host.docker.internal:1234/v1 (OpenAIConnectionError). Is it running with openai/gpt-oss-20b loaded?"}`. No stack trace.
- `POST /translate` (web UI) → **HTTP 503**, the page shows the same message in the error card.
- App container stayed `Up (healthy)`: the healthcheck uses `/health/live`, so LM Studio being down does not restart the app.

## 2026-10-11 12:00 · Phase 4 · Divergence: LM Studio settings from .env (requested by Eric)
- Type: divergence
- Divergence: containers no longer hard-code `LMSTUDIO_BASE_URL=http://host.docker.internal:1234/v1`.
  They read `LMSTUDIO_DOCKER_BASE_URL` (same default), because LM Studio now runs on another LAN machine.
- `LMSTUDIO_API_KEY` is now sent by the chat adapter, the embedder and the `/health` LLM check (default `lm-studio`).
  Compose also passes `LMSTUDIO_REASONING_EFFORT` and `LLM_TIMEOUT_SECONDS`.
- setup.sh failure (`ingest` exit 1, "password authentication failed"): `.env` Postgres credentials no longer
  matched the ones the `raej_pgdata` volume was created with. Fixed in `.env` only (no schema change).
- Tests: 3 new unit tests in tests/test_llm.py; full suite in container passes once the stack is up.

## 2026-10-11 12:30 · Phase 4 · Gate
- Type: gate
- Evidence:
  - `docker compose run --rm --no-deps app python -m pytest -q tests/test_e2e.py` (against the running stack) →
    `5 passed in 19.37s`.
  - Full suite: `pytest -q` → `205 passed`; `pytest -m live` → `5 passed`.
  - `GET /health` (LM Studio up, at http://192.168.1.57:1234/v1) → HTTP 200:

    ```json
    {"status":"ok","checks":{"database":{"ok":true},"registry":{"ok":true,"lang":"yopowi","counts":{"lexeme":3015,"sense":4402,"grammar_rule":68}},"llm":{"ok":true,"model":"openai/gpt-oss-20b","url":"http://192.168.1.57:1234/v1","detail":"reachable"},"embeddings":{"ok":true,"model":"text-embedding-nomic-embed-text-v1.5","count":4402}}}
    ```

  - LLM-down check: done (entry above): `/health` 503 degraded, `/api/translate` and the UI give a clean 503 message.
  - UI screenshot: `docs/prototype/screenshots/translate_how_we_got_this.png` ("The dog sleeps in the house." →
    `nohisu geoche khiknawch ko`, round trip 1.00, "How we got this" open). Taken with headless Chrome from the
    live `/translate` response; the `<details>` was set open in the saved HTML because headless Chrome cannot click.

## 2026-10-14 14:00 · Gate 0 · Plan and baseline
- Type: gate
- Evidence: `finished_prototype` @ `cbe5da1`, level with origin; 5 commits on `main` not in the branch
  (`8d59da1 4b52283 39371cd d1c7dfd b23f194`); `git merge-tree` dry run → 8 conflicts. LM Studio at 192.168.1.57:
  `openai/gpt-oss-20b` + `text-embedding-nomic-embed-text-v1.5` loaded (chat `pong`, embedding dim 768). Host Ollama
  0.34.0 on 127.0.0.1:11434 with `llama3.2:3b`, `deepseek-r1:14b` only (no Qwen, no nomic-embed-text).
  Baseline in the container: `pytest -m "unit or db or spark"` → `197 passed, 8 deselected`; `pytest -m live` → `5 passed`.

## 2026-10-14 15:05 · Gate 1 · Merge main: decisions from Eric
- Type: decision
- Grammar: **runtime SQL only** (main's design, spec 7.10). On `main`, `grammar_service.py` was docstrings +
  `NotImplementedError`; the four functions are now implemented as specified (`get_grammar_rules` uses GIN `@>`,
  `get_rules_by_kind`, `get_all_rules`, `get_morphology_info`), each taking `lang` and an optional connection.
- `init_db`: **hybrid**. Default = apply in place (idempotent, never drops; what `docker compose up` runs every time).
  The team's drop-and-re-create is kept as `--recreate` (asks twice) and `--yes` (no prompts). Also applies
  `gold_schema.sql` and drops the `gold` schema on re-create.
- Schema: **accepted** main's `lexeme.source` (`vulgar` | `supplement`, default `vulgar`) + upgrade `ALTER` + view column.
- Generated files committed on `main` (`data/bronze`, `data/silver`, `data/gold` parquet/crc, `evaluation/results/phase3.json`):
  **untracked** (`git rm --cached`; files kept on disk; `.gitignore` wins). `data/bronze` was not in the Gate 1 prompt
  but is the same kind of file, so it went too.

## 2026-10-14 15:05 · Gate 1 · Merge main: conflicts and resolutions
- Type: build
- `.env.example`: prototype block kept; main's Tailscale and `.local` URLs added as commented examples.
- `app/llm/lmstudio_adapter.py`, `docker-compose.yml`: prototype kept (already reads `LMSTUDIO_API_KEY`, the thing
  main's TODO / compose line added). `db/analytics_schema.sql`, `db/postgres_schema.sql`: main's version.
- `db/init_db.py`: main's file + the hybrid default (see decision). `architecture.md`: prototype's as-built text,
  updated for runtime grammar SQL and `lexeme.source`.
- `app/services/grammar_service.py`: main's contract, implemented.
- `requirements.txt`: `requests` re-added (removed in Phase 3 as unused; main's `app/llm/lmstudio_cli.py` imports it).
- `Claude outputs/` (spec, schema, PDF, ERD copies from main) merged as-is.

## 2026-10-14 15:05 · Gate 1 · Divergence: grammar read per request, not held in memory
- Type: divergence (from build plan Phase 3 "GrammarRegistry ... loaded once in the FastAPI lifespan")
- What changed: `GrammarRegistry` removed from `LanguageRegistry`. New `app/grammar.py`: `Grammar` (an index over one
  request's rules: forms by IPA and spelling, collisions, rendering; a value, not a cache) and `SqlGrammarSource`
  (`rules_for(tag_groups)` = `get_grammar_rules` per group; `grammar()` = `get_all_rules`). The router reads the grammar
  once per request; the English→target prompt uses `get_grammar_rules` per concept-tag group. The lexicon stays in memory.
- Selection semantics checked before switching: the prototype selected rules whose tags are *inside* a group; main's
  `@>` selects rules whose tags *contain* the group. Every group the English parser can emit is exactly one rule's tag
  set, so the two agree; measured on all 40 reference sentences → `40 sentences, 0 differ`. A db test keeps this true
  (`test_sql_source_selects_the_same_rules_as_the_static_source`).
- Startup check kept: the registry still refuses to start on an empty or mismatched database; grammar rules are counted
  with `SELECT count(*)` instead of being loaded.
- New behaviour proven: `test_grammar_change_is_visible_without_restart` edits TYPOLOGY in Postgres and the next
  request's prompt contains the change.
- Why `get_all_rules` and not `get_morphology_info` for the target-language parser: the parser reads *spelled* words,
  and `get_morphology_info` takes an IPA segment; spelling → IPA is ambiguous (pitfall 7), so the parser needs every
  form in both spellings. `get_morphology_info` is implemented and tested for the team.
- Tests: unit tests keep running without a database through `tests/fakes.py::StaticGrammarSource` (built from the
  `.vulgar` file); the SQL path is covered by `db` and `e2e` tests. Fewer tests moved to `db` than estimated in the
  Gate 1 question (estimate ~40; actual: 0 moved, 11 new `db` tests).

## 2026-10-14 15:05 · Gate 1 · Problems
- Type: problem
- Two of my new tests were wrong, not the code: (1) "ordered by kind, then rule_key" compared with Python's sort;
  Postgres collates `COLLISION.ᵐba` before `COLLISION.na`, Python after. Now compared with the DB order per kind.
  (2) I used `ⁿdi` as an affix form without a collision, but it is one (`ndi` = 'his' / 'thing'); now `ⁿd` (none) and
  `ⁿdi` (collision) are both asserted.
- Main's new tests had no pytest markers, so the documented `pytest -m "unit or db or spark"` silently skipped 20 of
  them. Added `unit` (19) and `live` (1, the opt-in LM Studio CLI test; its `RAEJ_LIVE_LMSTUDIO=1` skip kept).
- Main's `test_init_db.py` only ran with `RAEJ_TEST_DSN` set and dropped tables in whatever database that pointed at.
  It now creates and drops its own throwaway database. Assertions kept; the three re-create tests pass
  `recreate=True` (same meaning as main's default); `test_non_interactive_without_yes_stops` renamed
  `test_recreate_non_interactive_without_yes_stops`. Added 4 tests for the in-place default and the CLI.
- `docker compose run app ...` without `--no-deps` re-runs `ingest`, which rewrote `data/silver/*.parquet` mid-merge;
  `git rm --cached` then needed `-f` (index only, files kept).
- Follow-up for the team: put a marker on every new test, or it disappears from the marker-based runs.

## 2026-10-14 15:08 · Gate 1 · Gate
- Type: gate
- Evidence (all in the container):
  - New tests red first: `ModuleNotFoundError: No module named 'app.grammar'`, `module 'db.init_db' has no attribute
    'NEW_TABLES'` / `'confirm_recreate'`, `assert not hasattr(registry, "grammar")` failed.
  - `pytest -m "unit or db or spark"` → `242 passed, 9 deselected in 79.50s`; no unmarked tests left
    (`-m "not (unit or db or spark or live or e2e)"` → `no tests collected (251 deselected)`).
  - `docker compose up -d --build` → ingest `Database initialized (applied in place; pos seeded, 12 rows)`, exit 0;
    `/health` HTTP 200, all ok (lexeme 3015, sense 4402, grammar_rule 68, embeddings 4402).
  - `pytest -m "live or e2e"` → `10 passed, 1 skipped`; the skipped one with `RAEJ_LIVE_LMSTUDIO=1` → `1 passed`.
  - Fresh database: `python -m db.init_db` twice on a new empty database → both `exit 0`; 17 tables (public + gold),
    `vector` 0.8.7, `lexeme.source` present. Database dropped afterwards.

## 2026-10-14 15:20 · Gate 2 · Decisions from Eric
- Type: decision / divergence
- **Override of build plan rule 7** ("do not add Ollama"): the app must support LM Studio *or* Ollama, because the
  professor will run it herself with her own Postgres and Ollama.
- **Ollama chat model: `gpt-oss:20b`, not Qwen** (the Gate 2 brief said Qwen; Eric chose the same model as the LM Studio
  path, so LM Studio vs Ollama compares providers, not models). Embedding model: `nomic-embed-text`.
- **Schema change approved:** `dim_model.provider` CHECK now allows `ollama`.
- Answered up front for later gates (Eric away): if the 0.80 vector threshold is wrong for Ollama's embeddings, make it a
  per-model setting with measured evidence; the professor path in Gate 6 uses Ollama for chat **and** embeddings; small
  parser-robustness fixes (not prompt wording) are allowed if the Ollama eval shows failures; delete the top-level
  `main.py` in Gate 5. Eric also said to assume "yes" for every gate from here.

## 2026-10-14 15:35 · Gate 2 · Ollama behaviour verified
- Type: decision
- Host: Ollama 0.34.0 on `127.0.0.1:11434`. Containers reach it at `http://host.docker.internal:11434/v1` on Docker
  Desktop even though it only listens on localhost (same as LM Studio in P8). On Linux, Ollama may need `OLLAMA_HOST=0.0.0.0`.
- Embeddings first: `nomic-embed-text` via `/v1/embeddings` → **dim 768** (= `vector(768)`), host and container.
  LangChain `OpenAIEmbeddings(check_embedding_ctx_length=True)` → `400 {'message': 'invalid input type'}`; with `False`
  → dim 768. Same pitfall as LM Studio. Vectors differ from LM Studio's nomic build (first value 0.02682 vs 0.00693),
  so they must never be mixed; the different model ids keep them apart.
- Chat: `gpt-oss:20b` (20.9B, MXFP4, 13.8 GB) via `/v1/chat/completions`: message keys `content`, `reasoning`, `role`;
  `content: 'pong'`, reasoning in the separate `reasoning` field. `reasoning_effort: "low"` accepted (15 completion
  tokens vs 42 without). First call 19.1 s (model load), then ~1 s.
- LangChain `ChatOpenAI(base_url=…11434/v1, reasoning_effort="low")` → POST `/v1/chat/completions` with
  `reasoning_effort: low`, `content == 'pong'`, reasoning dropped. **The OpenAI-compatible endpoint works; no native
  adapter written.** Recorded both raw responses as `tests/fixtures/ollama_chat_gptoss_{low,default}.json`.

## 2026-10-14 15:50 · Gate 2 · Ollama provider built
- Type: build
- `app/llm/ollama_adapter.py`: `OllamaAdapter(LMStudioAdapter)`; the LM Studio adapter now reads its env prefix,
  defaults and error label from class attributes, so both share one code path. Env: `OLLAMA_BASE_URL`, `OLLAMA_MODEL`
  (`gpt-oss:20b`), `OLLAMA_REASONING_EFFORT`, `OLLAMA_API_KEY` (ignored by Ollama). `client.py` registers `ollama`.
- `app/llm/embeddings.py`: `EMBEDDING_PROVIDER=ollama` (`OLLAMA_EMBED_MODEL`, default `nomic-embed-text`); embedders now
  carry `provider` and `base_url`.
- `/health` (`app/state.py`): LLM and embedding checks are provider-aware. Local servers (LM Studio, Ollama): the model
  must be listed at `<base>/models` (Ollama's `:latest` suffix is ignored); embeddings also need vectors for that model.
- `db/analytics_schema.sql`: named CHECK `dim_model_provider_check` allows `ollama`, plus drop/add so existing
  databases upgrade on the next `init_db` (no data change).
- `docker-compose.yml`: `OLLAMA_*` passed through; containers use `OLLAMA_DOCKER_BASE_URL`
  (default `http://host.docker.internal:11434/v1`). `.env.example` documents it.
- Re-embedding on a model change: already true by design (`sense_embedding` is keyed `(sense_id, model)`; the embed
  job and every vector query filter on `model`). Proven by a new db test.
- Tests first (red: `ModuleNotFoundError app.llm.ollama_adapter`, `Unknown EMBEDDING_PROVIDER: 'ollama'`, health
  `False is True`, no `embeddings_check`, `CheckViolation` on `ollama`). `test_get_llm_client_defaults_to_lmstudio` used
  to assert that "ollama" is rejected; it now asserts an unknown name ("klingon") is rejected (the brief asked for this).

## 2026-10-14 16:00 · Gate 2 · Gate
- Type: gate
- Evidence (container):
  - `pytest -m "unit or db or spark"` → `252 passed, 10 deselected` (Gate 1: 242).
  - Stack rebuilt; `/health` HTTP 200 with `llm.provider: lmstudio`, `embeddings.provider: lmstudio`, count 4402.
  - `pytest -m "live or e2e"` (LM Studio config) → `11 passed, 1 skipped` (the opt-in CLI test), including
    `test_live_ollama_generate_and_embed` (Ollama `pong`, embedding dim 768).
  - `LLM_PROVIDER=ollama EMBEDDING_PROVIDER=ollama pytest -m live` → `6 passed, 1 skipped`. Full live embed of 4,402
    senses with Ollama; live translations (gpt-oss:20b on Ollama), all validity 1.00:
    `I eat apples.` → `kid cha-khipkhe otna-nong` · `The dog sleeps in the house.` → `nohisu geoche ko khiknawch` ·
    `We will walk to the river.` → `ni mba liws khalcho mbil` · `She ate the bread.` → `kankh hekhipkhe ngahki` ·
    `Do you see the big tree?` → `nda-lus gegch ughotte mbani` (llm 3.3–5.2 s each).

## 2026-10-14 16:10 · Gate 3 · Re-ingest with Ollama embeddings
- Type: build
- `docker compose run --rm -e EMBEDDING_PROVIDER=ollama ingest` → bronze skipped (unchanged), silver/gold as before,
  `embed 34.83 s {"model": "nomic-embed-text", "dim": 768, "embedded": 4402, "batches": 69}`. The LM Studio vectors stay
  in `sense_embedding` under their own model id; nothing is mixed.

## 2026-10-14 16:20 · Gate 3 · Vector threshold re-checked for Ollama's nomic-embed-text
- Type: decision
- Made the Phase 3 method repeatable: `python -m evaluation.threshold_probe [--embedding-provider …]` (correct-match
  similarity for the 30 OOV synonym probes; top-1 similarity for words with no equivalent; lowest 2-decimal cutoff above
  every negative). The Phase 3 negatives were never saved (the log names 5 of 10), so
  `evaluation/test_sentences/threshold_negatives.json` keeps those 5 and adds 5 new ones (marked draft).
- Results (both runs on the same probes):

  | Embedding model | R@5 | correct-match sim min / median | Phase 3's 5 negatives, max | kept at 0.80 | negatives ≥ 0.80 |
  |---|---|---|---|---|---|
  | LM Studio `text-embedding-nomic-embed-text-v1.5` | 29/30 | 0.727 / 0.849 | 0.799 (browse) | 22/30 | skyscraper→'tower' 0.846 |
  | Ollama `nomic-embed-text` | 29/30 | 0.710 / 0.845 | 0.794 (browse) | 22/30 | skyscraper→'tower' 0.829 |

- Decision: **keep 0.80 for both**. The two builds behave the same at 0.80 (same 22 kept, same single negative let through).
  The strict "above every negative" rule gives 0.85 / 0.83, but only because of the new near-meaning negatives
  (skyscraper→tower, laptop→notebook), the same kind Phase 3 accepted (espresso→coffee). Eric's pre-approved per-model
  setting was for "0.80 is wrong for Ollama"; it is not, so nothing changed. `VECTOR_SIMILARITY_THRESHOLD` still overrides.

## 2026-10-14 16:45 · Gate 3 · Evaluation on Ollama (gpt-oss:20b + nomic-embed-text)
- Type: gate evidence
- `docker compose run --rm --no-deps -e LLM_PROVIDER=ollama -e EMBEDDING_PROVIDER=ollama app python -m
  evaluation.run_eval --provider ollama --tag ollama_gptoss` → `evaluation/results/ollama_gptoss.json` (1107.4 s).

  | ID | Metric | LM Studio (phase3, 2026-10-11) | Ollama (ollama_gptoss) |
  |---|---|---|---|
  | RT | Round-trip fuzzy score (retrieval on) | mean 0.911 · median 1.000 · pass 80% | mean 0.918 · median 1.000 · pass 78% |
  | RT-F1 | Lemma-set F1 | 0.894 | 0.900 |
  | YV | Yopowi validity | 0.983 | 0.965 |
  | E1 | Retrieval on vs off | RT 0.911 vs 0.917 · YV 0.983 vs 0.344 · leak 2% vs 98% | RT 0.918 vs 0.916 · YV 0.965 vs 0.350 · leak 2% vs 98% |
  | E2 | Dictionary word accuracy | 184/200 = 92.0% | 188/200 = 94.0% |
  | R@5 | Retrieval recall, OOV probes | 29/30 | 29/30 |
  | LAT | Round trip p50 / p95 | 3100 / 4881 ms (llm p50 1442) | 7858 / 12314 ms (llm p50 3858) |

- JSON: **0 repair retries** in both runs (160 round-trip calls + 200 E2 calls each); no parse failures.
- Latency is not a like-for-like comparison: LM Studio runs on the M4 mini (192.168.1.57), Ollama on this MacBook,
  which also ran Docker and the eval.
- RT below 0.80 (Ollama): the known ones (s06/s24/s38 golch fish→meat; s30 tallest) plus future-particle `mba` read
  back as "should" (s14, s40: the mba collision), s03 walk→go (synonym), s15 progressive read as `nghaki` (the model
  misspelled ngahki 'bread', so the back step kept it as a word). s09/s28/s35 failed on LM Studio but passed here.
- E2: one row errored (`specimen`: NoKnownWordsError) — see the next entry; it was also wrong on LM Studio.

## 2026-10-14 16:55 · Gate 3 · Problem: spaCy lemma slips hid exact dictionary matches
- Type: problem (fixed under Eric's "small parser fixes allowed")
- Symptom: E2 `specimen` → `NoKnownWordsError` on Ollama (on LM Studio the vector fallback guessed and the output was
  `[specimen]`). Root cause: spaCy lemmatizes `specimen` → `speciman` (as if -men were a plural), so the exact gloss
  lookup missed. Scan of all 3,630 single-word glosses: **25** have a spaCy lemma that is not itself a gloss (clothes→clothe,
  politics→politic, sibling→sible, glacier→glaci, possess→posses, embed→embe, …).
- Fix (test first): if the lemma is not a known gloss but the word as written is, look up the word as written. A known
  lemma still wins (apples → apple). No prompt change. The final evals in Gate 6 include the fix.

## 2026-10-14 17:05 · Gate 4 · External Postgres option
- Type: build
- `docker-compose.external-db.yml` (override): gives the bundled `postgres` service a profile (`bundled-db`) so it does
  not start, resets `ingest`'s `depends_on` (`!reset {}`), and points `ingest`/`app` at
  `POSTGRES_DOCKER_HOST` (default `POSTGRES_HOST`) and `POSTGRES_PORT` from `.env`. Use with
  `docker compose -f docker-compose.yml -f docker-compose.external-db.yml up`, or `COMPOSE_FILE=…` in `.env`.
  Same localhost rule as LM Studio/Ollama: a Postgres on the host is `host.docker.internal` from a container.
- `docker-compose.yml`: app host port is `${APP_PORT:-8000}` (needed to run a second stack; useful if 8000 is taken).
- `db/init_db.py`: checks `pg_available_extensions` for `vector` **before any statement**; if missing it raises
  `PgVectorMissingError` with the server address and the fix (pgvector image or `postgresql-16-pgvector`), rolls back,
  and the CLI exits 2. Tests first (2 unit tests with a fake server without pgvector); red against the committed
  init_db: `has no attribute 'PgVectorMissingError'` and, for the CLI, the old code went on to `Applying postgres_schema.sql`.
- README "Use your own Postgres" and `.env.example` document the steps.

## 2026-10-14 17:10 · Gate 4 · Gate
- Type: gate
- Missing pgvector, real server: `postgres:16` (no pgvector) on :5434, `python -m db.init_db` from the app container →
  `init_db failed, no changes made: The pgvector extension is not available on the Postgres server at
  host.docker.internal:5434/raej. … Fix: use the pgvector/pgvector:pg16 image … No changes were made.` `exit 2`; tables
  created: 0. Container removed.
- External pgvector: `pgvector/pgvector:pg16` started separately on :5433 (user `prof`, db `profdb`); stack started as a
  separate project (`-p raej-ext`, `APP_PORT=8001`, `POSTGRES_DOCKER_HOST=host.docker.internal`, `POSTGRES_PORT=5433`)
  with both compose files → no `postgres` service created; `ingest` exit 0
  (`Database initialized (applied in place…)`, embed 4402 in 65.5 s); `/health` on :8001 HTTP 200 all ok;
  `POST /api/translate` "The dog sleeps in the house." → HTTP 200 `nohisu geoche khiknawch ko`, validity 1.0.
  Rows in the *external* database: lexeme 3015, sense_embedding 4402, fact_translation 2. Stack and container removed.
- `pytest -m "unit or db or spark"` → `256 passed, 10 deselected` (includes the Gate 3 and Gate 4 tests).

## 2026-10-14 17:40 · Gate 5 · Cleanup
- Type: build
- `.DS_Store`: 4 tracked files (`.DS_Store`, `data/`, `docs/prototype/`, `project_docs/`) → `git rm --cached` (kept on
  disk). They were **not** in `.gitignore` (the Gate 5 brief assumed they were); added `.DS_Store`.
- Top-level hello-world `main.py` deleted (Eric's choice). Nothing referenced it; it once shadowed the real app in the
  image (Phase 0). The entry point is `app/main.py`.
- Hard-coded language names found in code and fixed (test first; red: `cannot import name 'resolve_lang_code'`, and
  `'Klingon validity rate' in '| YV | Yopowi validity rate …'`):
  - `evaluation/run_eval.py` printed "Yopowi validity rate" → the language name from the registry
    (`results["lang_name"]`).
  - `app/state.py`, `run_eval.py`, `threshold_probe.py` defaulted `RAEJ_LANG_CODE` to `"yopowi"` → new
    `app.registry.resolve_lang_code`: the configured code, else the only language in the database, else a clear error
    listing the loaded codes. App startup log unchanged: `RAEJ ready: yopowi {...}`.
  - Left as is (configuration or documentation, not logic): compose defaults for `RAEJ_LANG_CODE` / source files, and
    `e.g. "yopowi"` in docstrings and the API field description.
- MongoDB: no code references left; only history (the schema comment "replaces the MongoDB grammar store", the build
  plan, this log). Two of my own test mistakes fixed along the way (a regex in the wrong word order; a results dict
  missing `latency`).
- Docs that contradict the as-built design (fixed in Gate 7): `architecture.md` says "MongoDB and Ollama were removed"
  and "Ollama removed by the team"; README says the app loads the grammar into memory and only describes LM Studio
  on the same machine; the build plan's rule 7 (no Ollama) is overridden (logged in Gate 2).

## 2026-10-14 17:45 · Gate 5 · Gate
- Type: gate
- `pytest -m "unit or db or spark"` → `258 passed, 10 deselected`; stack restarted, `/health` HTTP 200;
  `pytest -m "live or e2e"` → `11 passed, 1 skipped` (opt-in CLI live test).

## 2026-10-14 18:30 · Gate 6 · Final handoff from a clean state (LM Studio)
- Type: gate
- LM Studio on the M4 mini (192.168.1.57:1234), `LLM_PROVIDER=lmstudio`, `EMBEDDING_PROVIDER=lmstudio`.
- Steps 1–2: `docker compose down -v` → `docker compose up -d --build` → `ingest Exited (0)`, app healthy. Ingest:
  silver lexeme 3015 / sense 4402 / grammar_rule 68; gold sense_doc 4402, gloss_lookup 4380; embed
  `text-embedding-nomic-embed-text-v1.5` 4402 in 41.4 s; total 50.4 s.
- Step 3: `/health` HTTP 200, all checks ok (llm and embeddings `lmstudio` at `http://192.168.1.57:1234/v1`, count 4402).
- Step 4: `pytest -m "unit or db or spark"` → `258 passed, 10 deselected in 81.83s`.
- Step 5: `pytest -m "live or e2e"` → `11 passed, 1 skipped, 256 deselected in 123.93s` (skip = opt-in CLI test).
- Step 7, live API (HTTP 200 each):
  - EN→YO "The child eats the bread." → `ne ge-khipkhe ngahki`
  - YO→EN "kid ndikhipkhe golch" → "I ate meat."
  - round trip "We will walk to the river." → `ni mba liws khalcho mbil` → "We will walk to the river.", score 1.0
- Step 8: UI screenshot re-taken (`screenshots/translate_how_we_got_this.png`: "nohisu ge-oche ko khiknawch", round
  trip 1.00).
- Step 6: `run_eval --provider lmstudio --tag final` (1631.7 s):

| ID | Metric | Result |
|---|---|---|
| RT | Round-trip fuzzy score (retrieval on) | mean 0.871 · median 1.000 · pass rate 65% (≥0.8) · n=40 |
| RT-F1 | Lemma-set F1 (retrieval on) | mean 0.855 |
| YV | Yopowi validity rate (retrieval on) | mean 0.944 |
| E1 | Retrieval on vs off | RT 0.871 vs 0.920 (Δ -0.049) · YV 0.944 vs 0.335 (Δ +0.609) · English left in [brackets] 0% vs 92% |
| E2 | Dictionary word accuracy | 186/200 = 93.0% (seed 4160) |
| R@5 | Retrieval recall, OOV probes | 29/30 = 96.7% |
| LAT | End-to-end round trip | p50 11860 ms · p95 20814 ms · parse p50 3 ms · retrieve p50 0 ms · llm p50 5930 ms · back p50 5596 ms |

## 2026-10-14 18:40 · Gate 6 · Problem: final LM Studio RT below Phase 3
- Type: problem
- RT 0.871 / pass 65% vs Phase 3 0.911 / 80%; latency about 4× higher (p50 11.9 s vs 3.1 s).
- Checked: the prompts are the same as Phase 3 for 40/40 sentences (same rules, entries and OOV lists); 0 JSON repair
  retries. The failing sentences are model misspellings of words that were in the prompt (`gelis`, `wooche`,
  `hibmani`, `napye`), not missing retrieval.
- Most likely cause: LM Studio server settings changed between runs. The model is now loaded with a 38,447-token
  context (8,192 in Phase 3), which also explains the slower answers. The same code on Ollama scores 0.918 (Gate 3)
  and 0.903 (below).
- Decision: report the numbers as measured; did not change Eric's LM Studio settings.

## 2026-10-15 13:50 · Gate 6 · Professor's path from scratch on Ollama
- Type: gate
- `LLM_PROVIDER=ollama EMBEDDING_PROVIDER=ollama` (Ollama 0.34.0 on this Mac, `gpt-oss:20b` + `nomic-embed-text`).
- Steps 1–2: `docker compose down -v` → `docker compose up -d --build` → `ingest Exited (0)`
  (`Database initialized (applied in place…)`, embed `nomic-embed-text` 4402 in 35.6 s, total 44.7 s); app healthy.
- Step 3: `/health` HTTP 200: llm `{"provider":"ollama","model":"gpt-oss:20b","url":"http://host.docker.internal:11434/v1"}`,
  embeddings ollama `nomic-embed-text` count 4402, all ok.
- Step 7, live API (HTTP 200 each, same outputs as LM Studio):
  - EN→YO "The child eats the bread." → `ne ge-khipkhe ngahki` (5948 ms, first request after start)
  - YO→EN "kid ndikhipkhe golch" → "I ate meat." (1620 ms)
  - round trip "We will walk to the river." → `ni mba liws khalcho mbil` → "We will walk to the river.", score 1.0 (2988 ms)
- `run_eval --provider ollama --tag final_ollama` (470.0 s):

| ID | Metric | Result |
|---|---|---|
| RT | Round-trip fuzzy score (retrieval on) | mean 0.903 · median 1.000 · pass rate 75% (≥0.8) · n=40 |
| RT-F1 | Lemma-set F1 (retrieval on) | mean 0.879 |
| YV | Yopowi validity rate (retrieval on) | mean 0.960 |
| E1 | Retrieval on vs off | RT 0.903 vs 0.916 (Δ -0.013) · YV 0.960 vs 0.370 (Δ +0.590) · English left in [brackets] 0% vs 98% |
| E2 | Dictionary word accuracy | 186/200 = 93.0% (seed 4160) |
| R@5 | Retrieval recall, OOV probes | 29/30 = 96.7% |
| LAT | End-to-end round trip | p50 3328 ms · p95 6000 ms · parse p50 3 ms · retrieve p50 0 ms · llm p50 1718 ms · back p50 1536 ms |

- LAT depends on machine load, not on the code: the same Ollama setup measured p50 7858 ms in Gate 3 (other work
  running on the Mac) and 3328 ms here. Compare latency only within one run.
- Step 9: `git log --oneline` → `964e9c6` (Gate 7 doc drafts, committed by Eric), `eaf6c88 gate-5`, `a3cd9ed gate-4`,
  `5bb9755 gate-3`, `e2f972c gate-2`, `1ec445d gate-1`, `e2e56e0 phase-4`, …

## 2026-10-15 13:55 · Gate 6 · Problem: switching branches deleted the local eval results
- Type: problem
- `evaluation/results/*.json` are untracked on this branch (Gate 1 decision) but were committed on `eric`. Checking out
  `eric` and then `finished_prototype` again removed them from disk (git deletes files that the old branch tracked and
  the new one doesn't).
- Fix: restored from the `eric` commit with `git show eric:<path> > <path>` (phase3, ollama_gptoss, final, threshold
  files). Lesson: keep generated results out of every branch, or copy them somewhere outside the repo before switching.

## 2026-10-15 14:10 · Gate 7 · Documentation
- Type: docs
- `BUILD_REPORT.md` (all 10 sections of §10.2): summary table with both final runs; section 7 with the four full runs
  side by side (Phase 3, Gate 3 Ollama, final LM Studio, final Ollama), both `run_eval` tables, and why the final
  LM Studio RT is lower; failing sentences updated from the final runs (golch: s06 s13 s24 s38 in both; mba → "should":
  s14 LM Studio, s40 Ollama); latency caveat updated (Ollama p50 7.9 s in Gate 3, 3.3 s in the final run).
- README (LM Studio or Ollama, two-URL config, own Postgres, tests, evaluation run time 7–27 min, other languages) and
  `architecture.md` (Ollama, external DB, runtime SQL grammar, changes table) drafted earlier and committed by Eric in
  `964e9c6`; README run time corrected here.
- Stack returned to the default `.env` (LM Studio): `docker compose up -d` → ingest exit 0 (re-embedded 4402 for
  `text-embedding-nomic-embed-text-v1.5` in 36.5 s; the Ollama vectors stay, keyed by model), `/health` HTTP 200 all ok.

## 2026-10-15 14:15 · Gate 7 · Gate
- Type: gate
- `pytest -m "unit or db or spark"` → `258 passed, 10 deselected in 68.26s`.
- Prototype complete. Not pushed.

## 2026-10-15 17:35 · Post-handoff · Gold set and whole-context baseline (RAG at 8K vs full dictionary at 38K)
- Type: evaluation
- New: `evaluation/test_sentences/gold_sentences.json` (25 Yopowi/English pairs with known answers, supplied by Eric) and
  `evaluation/gold_eval.py` (`--mode rag|full`), scored in both directions against the answers (exact after
  lowercasing and dropping punctuation and hyphens; character similarity; word F1; YV). Tests first
  (`tests/test_gold_eval.py`, red: `No module named 'evaluation.gold_eval'`, then `cannot import name 'english_index'`).
  `pytest -m "unit or db or spark"` → `267 passed, 10 deselected`.
- `full` mode = no retrieval: the whole dictionary and all 68 grammar rules in every prompt (about 28.5K–29.2K
  tokens), same model, same JSON contract.
- LM Studio context set from here through its REST API (`POST /api/v1/models/load`, `context_length`, `parallel 1`).
  - RAG at 8,192: gold set EN→YO 13/25 exact, YO→EN 23/25 exact. Standard eval (`--tag final_8k`): RT 0.898 · 75%,
    YV 0.954, E2 93.5%, LAT p50 13.0 s, against 0.871 · 65% at 38K. The bigger context is not what made LM Studio slow.
  - Whole context at 38,447: the M4 mini ran out of GPU memory after about 6 calls (`[METAL] Command buffer execution
    failed: Insufficient Memory`), twice, including right after a reload. Not usable there.
  - Restored afterwards: 38,447, `parallel 4` (the settings found).
- Moved to Ollama on the MacBook (48 GB), Eric's choice, both modes on the same machine. Context set with two model
  variants that reuse the `gpt-oss:20b` weights (`ollama create gpt-oss-ctx8k` / `gpt-oss-ctx38k`, `PARAMETER num_ctx`).
- Problem: first whole-context run 0/25 exact. Debugged by reading the model's reasoning:
  - Not truncation: the model quoted the first and last dictionary lines exactly.
  - The model could not look words up: its reasoning looped ("We have 'eat' as 'eat' maybe…") for 3,500 tokens and it
    answered `kid [eat] [bread]`; asked only "which words mean bread, eat, I?" it invented `yik` and `i`.
    High reasoning effort: same loop, 9,404 output tokens, empty answer.
  - Cause: the list was target-first (`khipkhe (verb): eat`); English → target needs a lookup by English meaning.
    With an English-first index (`eat: khipkhe`, sorted by English) the same prompt gave `kid chakhipkhe ngahki`.
  - Trap: the first English-first index (with part-of-speech labels) was 35.9K tokens; with the grammar it went over
    38,447 and **Ollama silently dropped the start of the prompt** (reported 19,226 prompt tokens, grammar gone).
    Without the labels: 28.5K. Check `usage.prompt_tokens` against the expected size.
  - Fix: `english_index()` for EN→YO; target-first dictionary kept for YO→EN.
- Results, Ollama `gpt-oss:20b`, gold set (25 pairs per direction):

| Mode · context | Direction | Exact | Similarity | Word F1 | YV | LAT p50 · p95 |
|---|---|---|---|---|---|---|
| RAG · 8K | EN→YO | 12/25 = 48% | 0.883 | 0.850 | 0.947 | 1.7 s · 5.2 s |
| RAG · 8K | YO→EN | 20/25 = 80% | 0.951 | 0.951 | – | 1.5 s · 2.8 s |
| Whole context · 38K | EN→YO | 5/25 = 20% | 0.734 | 0.591 | 0.833 | 5.4 s · 124 s |
| Whole context · 38K | YO→EN | 0/25 = 0% | 0.480 | 0.276 | – | 27 s · 137 s |

- Reading: retrieval wins clearly in both directions. Whole context fails worst on YO→EN because the words are
  inflected (`chakhipkhe` = cha- + khipkhe) and the model has to strip affixes before it can look them up; it reads
  them as unrelated entries ("Kid chakhipkhe ngahki." → "I enjoy leisure."). The RAG pipeline's foreign parser does
  that step in code. Prompts are 45× larger (about 29K vs 650 tokens) and much slower.
- RAG misses on the gold set point at grammar gaps, not retrieval: copula `geu` (model writes `gewa`), possessor after
  the noun (`nohisu kigch` = my dog; model writes `kigch nohisu`), `ndik` as object pronoun, `chakimb`/`itkimbikhsa`
  verb forms, and `golch` (fish) read back as meat.
- Result files (not committed): `evaluation/results/gold_rag_8k.json`, `final_8k.json`, `gold_full_38k_oom.json`,
  `gold_full_38k.json` (LM Studio, OOM), `gold_rag_8k_ollama.json`, `gold_full_38k_ollama.json`.
