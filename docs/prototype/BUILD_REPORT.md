# RAEJ Reference Prototype: Build Report

**Branch:** `finished_prototype` · **Built:** 2026-10-10 to 2026-10-15 · **Audience:** the team rebuilding RAEJ
**Companion:** [`BUILD_LOG.md`](BUILD_LOG.md) has every event with exact commands and output. This report is the
summary; when a number here looks surprising, the log has the evidence.

---

## 1. Summary

RAEJ translates between English and a constructed language (Yopowi) using only a dictionary and a grammar. The
prototype works end to end: source files → Bronze/Silver/Gold data pipeline (Postgres + PySpark) → embeddings
(pgvector) → retrieval → an LLM that applies the grammar → a web UI and a JSON API, all started by
`docker compose up`. It runs on either **LM Studio** or **Ollama** (same `gpt-oss-20b` chat model and `nomic-embed-text`
embeddings), and against the bundled Postgres or your own.

Final evaluation (Gate 6, from a wiped database; full tables in section 7):

| Metric | LM Studio (`final`) | Ollama (`final_ollama`) |
|---|---|---|
| RT round trip, mean · pass rate (≥0.8) | 0.871 · 65% | 0.903 · 75% |
| RT median | 1.000 | 1.000 |
| YV target-language validity | 0.944 | 0.960 |
| E2 dictionary words | 186/200 = 93.0% | 186/200 = 93.0% |
| R@5 out-of-dictionary probes | 29/30 | 29/30 |
| LAT round trip p50 | 11.9 s | 3.3 s |

Both runs: `gpt-oss-20b` (reasoning effort low) + nomic-embed-text, 40 reference sentences, threshold 0.80. LM Studio
ran on the M4 mini, Ollama on the MacBook. The LM Studio run is below its own Phase 3 result; see section 7.

**What works:** dictionary words are found reliably (E2 above 90%); the grammar is applied well enough that most
sentences survive a round trip unchanged (median round-trip score 1.0); the target-language output is almost all real
words (YV 0.94–0.96); the LLM always returned valid JSON (no repair retries in any final run); the system degrades
clearly (503 when the LLM is down, 422 when nothing is in the dictionary, never a stack trace).

**What doesn't (yet):** words with two unrelated meanings (`golch` = fish *and* meat) come back with the wrong one;
the future particle `mba` is also the word "should"; possessive placement is undocumented in the grammar; out-of-
dictionary words that only look similar get matched wrongly (devour → devastate). The round-trip score alone cannot be
trusted: with the dictionary switched off it stays just as high, because the LLM leaves English in brackets and the
back step reads it (section 7).

## 2. Build sequence

Each phase ended with a gate (tests + evidence in the log) and a commit. The order follows the data: nothing
downstream can be tested until the stage before it produces real rows.

| Step | Commit | What was built (main files) | Why at this point |
|---|---|---|---|
| Preflight | `776da15` | checks P1–P16 only (Docker, LM Studio models, Java, packages, source data) | catch environment problems (no Java 17 on Debian trixie, spaCy model missing on the host) before writing code |
| Phase 0 | `aa76199` | `app/Dockerfile` (Python 3.14, Java 21), `docker-compose.yml` (postgres → ingest → app), `.dockerignore`, `pytest.ini` markers, `tests/conftest.py` (fresh test DB per run), smoke tests | every later test runs in this container |
| Phase 1 | `17652bf` | schema (`db/postgres_schema.sql`, `analytics_schema.sql`), `db/init_db.py`, parsers (`app/ingestion/parse_dictionary.py`, `parse_grammar.py`), loader (`load.py`, `run_ingestion.py`), `db/queries.sql` | the Silver tables are the source of truth for everything else |
| Phase 2 | `0c24c10` | `app/pipeline/bronze.py`, `silver_snapshot.py`, `gold_spark.py` (PySpark), `load_gold.py`, `embed.py`, `python -m app.pipeline run` | retrieval needs Gold `sense_doc` text and the embeddings |
| Phase 3 | `1fa55c9` | `app/registry.py`, English parser (concept-tag groups), retrieval (exact → vector → OOV), LLM adapters, translator (JSON + one repair), foreign parser + router (pulled forward), `evaluation/*` | the evaluation needs both directions, so the target → English parser came early |
| Phase 4 | `e2e56e0` | JSON API, web UI with "How we got this", `/health`, `fact_translation` logging, e2e tests, LLM-down check, screenshot | integration on top of a tested core |
| Gate 1 | `1ec445d` | merge of the team's `main`: grammar read with SQL per request (`app/services/grammar_service.py`, `app/grammar.py`), hybrid `init_db`, `lexeme.source` | the team's design decisions win; the prototype adapts |
| Gate 2 | `e2f972c` | `app/llm/ollama_adapter.py`, Ollama embeddings, provider-aware `/health`, `dim_model` CHECK allows `ollama` | the professor runs Ollama |
| Gate 3 | `5bb9755` | evaluation on Ollama, `evaluation/threshold_probe.py`, lemma-slip fix in the English parser | prove the Ollama path is as good, not just that it runs |
| Gate 4 | `a3cd9ed` | `docker-compose.external-db.yml`, pgvector check in `init_db`, `APP_PORT` | the professor runs her own Postgres |
| Gate 5 | `eaf6c88` | cleanup: `.DS_Store`, hello-world `main.py`, no hard-coded default language | hand-off hygiene |
| Gate 6 | `91b902c` | clean-from-scratch handoff on both providers, final evaluation | prove it |
| Gate 7 | (this) | this report, README, architecture | document what was proved |

## 3. Problems encountered and how they were solved

Time cost is the rough time lost before the fix was clear.

| Problem | Symptom | Root cause | Fix | Time cost | Advice for the team |
|---|---|---|---|---|---|
| No Java 17 | `apt-get install openjdk-17-jre-headless` → "no installation candidate" | `python:*-slim` is Debian trixie, which only ships Java 21/25 | `openjdk-21-jre-headless` (PySpark 4.2 supports it) | 15 min | check what the base image really ships before pinning versions |
| Broken image hidden by a bind mount | `uvicorn app.main:app` would import the hello-world `main.py` | `COPY . /srv/app` put the repo root at `/srv/app`; a code bind mount hid it | `WORKDIR /srv/raej` + `COPY . .`, no code bind mount | 20 min | test the image without bind mounts |
| Secrets and 482 MB in the image | `COPY . .` would copy `.venv` and `.env` | no `.dockerignore` | added `.dockerignore` | 5 min | add `.dockerignore` on day one |
| Old database volume | Postgres rejects the `.env` credentials | a volume created earlier with other credentials is reused | new volume name; later (setup.sh) `.env` restored to the volume's credentials | 30 min total | Postgres only reads `POSTGRES_USER/PASSWORD` when the volume is **new**; `down -v` resets |
| CSV header is the language name | reading the column by name would hard-code "Yopowi" | Vulgar Lang export format | read columns by position | 10 min | keep code language-agnostic from the first parser |
| Recipe grammar gap | `interrupt : v = between-break:v` breaks the spec's recipe grammar | real data has a second base after a hyphen | a non-ALL-CAPS token after `-` starts another base | 20 min | test the spec's grammar against every row, not examples |
| Ambiguous derivation bases | spec rule "lowest lexeme_id" picks `gegch` (14-sense hub) for `study` | 62 bases have homographs | prefer the candidate whose IPA is inside the derived word | 30 min | log every heuristic decision as a warning |
| LangChain embeddings vs local servers | LM Studio 400 "'input' field must be a string…"; Ollama 400 "invalid input type" | `check_embedding_ctx_length=True` sends token ids | `check_embedding_ctx_length=False` | 20 min (once per server) | keep the flag; it applies to both servers |
| Spark partitions | `repartition("lang_id")` → 1 partition | one language = one key | `repartition(N, "lang_id")`; documented that partitioning only helps with several languages | 15 min | say so in the Sprint 3 report rather than over-claim |
| Noisy target-language analyses | `ndikult` got 3 readings; `nong` read as ong + superlative | affix rules applied without word-class and agreement constraints | one agreement affix per word; affix must match the stem's POS; conditions on the stem's IPA | 45 min | write the morphology constraints down; the grammar export doesn't state them |
| Vector false matches | devour → `khitutsne` 'devastate' (0.844) | embeddings match surface form, not meaning | threshold 0.80 measured on 30 synonyms + 10 negatives; below it the word stays OOV | 1 h | measure the threshold; never guess it |
| Hyphenated affixes from the LLM | `cha-khipkhe` tokenized as two words, validity dropped | the model writes affixes with hyphens despite the prompt | join letters around hyphens into one token; prompt says "no hyphen" | 20 min | make the parser tolerant; prompts alone don't stop it |
| Round trip misleads | retrieval off: RT 0.917 but YV 0.34 | the LLM leaves English in [brackets] and the back step reads it | report YV and the English-leak rate next to RT | 30 min | never use round trip alone |
| `.local` hostname hang | the LM Studio CLI waited a full timeout | Python tries the mDNS IPv6 address first; curl uses happy eyeballs | use the IP (or a connect-timeout tuple) | 30 min | prefer IPs for LAN servers from Python |
| `setup.sh` ingest exit 1 | "password authentication failed for user postgres" | `.env` changed after the volume was created | `.env` back to the volume's credentials | 15 min | see "old database volume" |
| Team `init_db` vs compose | team version stops (exit 1) or drops all data when tables exist; compose runs it on every `up` | different use cases (manual reset vs automatic start) | default: apply in place; `--recreate`/`--yes` keep the team's behaviour | 30 min | separate "upgrade" from "reset" |
| Tests silently skipped | `pytest -m "unit or db or spark"` skipped 20 merged tests | tests without a marker are deselected by `-m` | added markers; checked with `-m "not (unit or db or spark or live or e2e)"` → 0 | 10 min | every test needs a marker |
| Collation in a test | Python sort ≠ `ORDER BY` for `COLLISION.ᵐba` vs `COLLISION.na` | Postgres collation | compare with the DB's own order | 5 min | don't re-sort DB output in Python to check it |
| Analytics CHECK blocks Ollama | `dim_model.provider` only allowed `lmstudio`/`openai` | schema written before Ollama came back | named CHECK + drop/add upgrade (approved schema change) | 10 min | name constraints so they can be upgraded |
| spaCy lemma slips | E2 `specimen` → "none of the words are in the dictionary" | spaCy: specimen → "speciman" (25 of 3,630 glosses affected) | if the lemma isn't a gloss but the word is, use the word | 20 min | check lemmatizer output against your own vocabulary |
| External Postgres without pgvector | (prevented) | plain Postgres images lack pgvector | `init_db` checks first, clear message, exit 2, no changes | 15 min | fail early with the fix in the message |
| Comparing latency across machines | Gate 3: Ollama 2.5× slower than LM Studio; final runs: LM Studio 3.6× slower than Ollama | Ollama ran on the MacBook (with Docker and the eval, under varying load); LM Studio on the M4 mini, whose context was raised to 38k between runs | reported, not "fixed"; LAT is not comparable across runs | — | benchmark providers on the same machine with the same settings |

## 4. Architecture and tool changes made during the build

| Area | Original plan | As built | Reason |
|---|---|---|---|
| Python | 3.12 | 3.14 | Eric preferred 3.14; PySpark 4.2, spaCy 3.8 and pandas < 3 all verified on it |
| Java | OpenJDK 17 | OpenJDK 21 | Debian trixie has no 17 |
| pandas | latest | `< 3` | PySpark warns it does not support pandas 3 yet |
| Vector store | LangChain `PGVector` tables | own `sense_embedding` table + SQL | real foreign keys to `sense`, one vector per sense per model |
| Foreign (target → English) parser | LLM-based | rule-based affix analysis; the LLM picks among the readings | the grammar is regular; analyses are checkable and feed the validity metric |
| Foreign parser timing | Phase 4 | Phase 3 | the Phase 3 round-trip evaluation needs it |
| Derivation bases | lowest `lexeme_id` | prefer the candidate inside the derived word's IPA | the spec rule picked hubs (62 ambiguous bases) |
| Grammar at runtime | in-memory `GrammarRegistry` loaded at startup | read from Postgres on every request (`grammar_service`) | the team's design on `main`: always the latest ingest; the LLM dominates latency |
| `init_db` | apply schema | apply in place by default; `--recreate` / `--yes` drop and re-create | compose runs it on every start; the team's reset kept as opt-in |
| LLM providers | LM Studio + OpenAI; "do not add Ollama" | LM Studio + Ollama (both tested), OpenAI kept untested | the professor runs Ollama (rule overridden by Eric in Gate 2) |
| Ollama model | (brief: Qwen) | `gpt-oss:20b` | Eric's choice: same model on both providers, so the comparison isolates the provider |
| Database location | bundled container only | bundled or your own (`docker-compose.external-db.yml`) | the professor runs her own Postgres |
| Schema additions | reference schema | + `lexeme.source` (team), + `gold` schema, + `dim_model` CHECK allows `ollama` | team decision; Gold tables; Ollama logging |
| Default language | `yopowi` default in config code | the only language in the database, else `RAEJ_LANG_CODE` | no language name in code |
| Dependencies | plan list | dropped `langchain`, `langchain-community`, `langchain-postgres`, `scikit-learn`; `requests` re-added for the team's CLI | only what is imported |

## 5. As-built architecture

```mermaid
flowchart LR
  LLM[LLM server<br/>LM Studio :1234 or Ollama :11434<br/>gpt-oss-20b + nomic-embed-text]
  subgraph compose[docker compose]
    PG[(Postgres 16 + pgvector<br/>bundled or your own)]
    ING[ingest: init_db + pipeline<br/>one-shot]
    APP[app: FastAPI :8000]
  end
  SRC[data/conlang<br/>dictionary.csv + .vulgar] --> ING
  ING -- Bronze files, Silver tables, Gold via Spark, embeddings --> PG
  ING -- embeddings --> LLM
  APP -- lexicon at startup; grammar, vectors, fact rows per request --> PG
  APP -- chat + query embeddings --> LLM
```

Request flow (English → target): the **router** checks the language pair → the **English parser** (spaCy) produces
lookup lemmas and concept-tag groups → **retrieval** finds each lemma: exact gloss match first (most specific word
first, hub words trimmed), then pgvector similarity ≥ 0.80, else out-of-vocabulary → `get_grammar_rules` selects the
grammar rules for each tag group (SQL `concept_tags @>`) → the **translator** builds a `ChatPromptTemplate` (rules +
entries + OOV list) and asks for JSON → the reply's final answer is parsed (one repair retry) → the **foreign parser**
re-reads the output to compute validity → optional round trip → a `fact_translation` row.

Target → English: the foreign parser tokenizes (longest multi-word entries first) and lists every reading of each
word (dictionary word, or stem + up to two affixes, collisions flagged) → the LLM picks the reading with the grammar.

Full detail: [`architecture.md`](../../architecture.md).

## 6. Test inventory

268 tests, all run inside the app container. Counts per marker (some tests carry two markers):

| Marker | Tests | What they prove |
|---|---|---|
| `unit` | 214 | parsers (dictionary, grammar, recipes, collisions), affix analysis, tag groups, prompt building, JSON repair, final-answer extraction on recorded LM Studio and Ollama responses, provider factories, health checks, metrics, `init_db` prompts and the pgvector check, the team's LM Studio CLI |
| `db` | 42 | real Postgres + pgvector: ingest counts and idempotency, Gold tables, embed idempotency and re-embedding on a model change, retrieval order, runtime grammar SQL (incl. "an edit is visible without restart"), `init_db` in-place / re-create / upgrade paths, fact rows |
| `spark` | 8 | the PySpark Gold job on fixtures and on the real data |
| `live` | 7 | real LLM servers: LM Studio chat + embeddings, Ollama chat + embeddings, a full live embed run, five live translations (validity ≥ 0.8) |
| `e2e` | 5 | the running stack: `/health`, both API directions, the UI form, a friendly error on empty input |

By file: `test_ingestion` 52, `test_controller` 49, `test_pipeline` 25, `test_llm` 24, `test_lmstudio_cli` 21,
`test_init_db` 17, `test_api` 14, `test_registry` 14, `test_evaluation` 12, `test_grammar_service` 11,
`test_smoke` 11, `test_lemmatizer` 7, `test_services` 6, `test_e2e` 5.

**Coverage gaps:** no automated test for "LLM down" (checked manually, Phase 4 log); the OpenAI provider is untested;
the external-Postgres mode was verified by hand (Gate 4) rather than by a test; no load or concurrency tests; the UI is
tested through HTTP (no browser test); the reference sentences and probes are drafts nobody has reviewed yet.

## 7. Evaluation results and analysis

Metrics (build plan §8.6): **RT** round-trip fuzzy score (primary), **RT-F1** lemma-set F1, **YV** share of output
words that are real target-language words, **E1** retrieval on vs off, **E2** accuracy on 200 dictionary words,
**R@5** vector recall for 30 out-of-dictionary synonyms, **LAT** latency.

All four full runs, side by side (result files in `evaluation/results/`, not committed; tables copied into
[`BUILD_LOG.md`](BUILD_LOG.md)):

| Metric | Phase 3 · LM Studio | Gate 3 · Ollama | **Final · LM Studio** | **Final · Ollama** |
|---|---|---|---|---|
| RT mean · median · pass | 0.911 · 1.000 · 80% | 0.918 · 1.000 · 78% | **0.871 · 1.000 · 65%** | **0.903 · 1.000 · 75%** |
| RT-F1 | 0.894 | 0.900 | **0.855** | **0.879** |
| YV | 0.983 | 0.965 | **0.944** | **0.960** |
| E1 RT on vs off | 0.911 vs 0.917 | 0.918 vs 0.916 | **0.871 vs 0.920** | **0.903 vs 0.916** |
| E1 YV on vs off | 0.983 vs 0.344 | 0.965 vs 0.350 | **0.944 vs 0.335** | **0.960 vs 0.370** |
| E1 English in [brackets] on vs off | 2% vs 98% | 2% vs 98% | **0% vs 92%** | **0% vs 98%** |
| E2 | 184/200 = 92.0% | 188/200 = 94.0% | **186/200 = 93.0%** | **186/200 = 93.0%** |
| R@5 | 29/30 | 29/30 | **29/30** | **29/30** |
| LAT p50 · p95 | 3.1 s · 4.9 s | 7.9 s · 12.3 s | **11.9 s · 20.8 s** | **3.3 s · 6.0 s** |
| Run time | 416 s | 1107 s | **1632 s** | **470 s** |

Phase 3 and the final LM Studio run are the same code path except the Gate 1 merge (grammar read with SQL per request,
proved identical on 40 sentences by `test_grammar_service`) and the Gate 3 lemma fix.

**Final · LM Studio** (`openai/gpt-oss-20b` + `text-embedding-nomic-embed-text-v1.5`, `--tag final`), as printed by `run_eval`:

| ID | Metric | Result |
|---|---|---|
| RT | Round-trip fuzzy score (retrieval on) | mean 0.871 · median 1.000 · pass rate 65% (≥0.8) · n=40 |
| RT-F1 | Lemma-set F1 (retrieval on) | mean 0.855 |
| YV | Yopowi validity rate (retrieval on) | mean 0.944 |
| E1 | Retrieval on vs off | RT 0.871 vs 0.920 (Δ -0.049) · YV 0.944 vs 0.335 (Δ +0.609) · English left in [brackets] 0% vs 92% |
| E2 | Dictionary word accuracy | 186/200 = 93.0% (seed 4160) |
| R@5 | Retrieval recall, OOV probes | 29/30 = 96.7% |
| LAT | End-to-end round trip | p50 11860 ms · p95 20814 ms · parse p50 3 ms · retrieve p50 0 ms · llm p50 5930 ms · back p50 5596 ms |

**Final · Ollama** (`gpt-oss:20b` + `nomic-embed-text`, `--tag final_ollama`), as printed by `run_eval`:

| ID | Metric | Result |
|---|---|---|
| RT | Round-trip fuzzy score (retrieval on) | mean 0.903 · median 1.000 · pass rate 75% (≥0.8) · n=40 |
| RT-F1 | Lemma-set F1 (retrieval on) | mean 0.879 |
| YV | Yopowi validity rate (retrieval on) | mean 0.960 |
| E1 | Retrieval on vs off | RT 0.903 vs 0.916 (Δ -0.013) · YV 0.960 vs 0.370 (Δ +0.590) · English left in [brackets] 0% vs 98% |
| E2 | Dictionary word accuracy | 186/200 = 93.0% (seed 4160) |
| R@5 | Retrieval recall, OOV probes | 29/30 = 96.7% |
| LAT | End-to-end round trip | p50 3328 ms · p95 6000 ms · parse p50 3 ms · retrieve p50 0 ms · llm p50 1718 ms · back p50 1536 ms |

**Why the final LM Studio run is lower than Phase 3.** The prompts sent to the model were identical for all 40
sentences (same entries, rules and OOV lists), and no reply needed a repair. The extra failures are the model
misspelling words it was given (`gelis`, `wooche`, `hibmani`, `napye`). Between the two runs the LM Studio model was
reloaded with a 38,447-token context (8,192 before), and the answers became about 4× slower, so the server settings
changed. The same code on Ollama scored 0.918 and 0.903. The numbers are reported as measured; nobody re-tuned the
server to get a better result. The spread between runs (0.87–0.92) is the honest error bar for 40 sentences.

**Where round trip misleads.** With retrieval off, RT stays about as high as with retrieval on, yet YV falls to about
0.35: 98% of the forward outputs keep English words in [brackets], and the back translation simply reads them. RT
must always be reported with YV and the English-leak rate; on its own it measures "did the meaning survive", not
"was the output in the target language".

**Validity failures.** YV counts a word as valid if it is a dictionary word or a stem plus a valid affix. That can be
fooled: in Phase 3 the model wrote `hegch` (should be he- + gegch); `hegch` happens to parse, so it counted as valid
while the back translation was nonsense. YV is a floor on invented words, not proof of correct morphology.

**Hub words.** Words with many senses (kult: 29) are shown to the LLM as the matched sense plus "(also: …, +N more)",
and the more specific word wins ties (eat → khipkhe before kult). This works: no hub-word failures in the final runs.
The real problem is two unrelated meanings in one word: `golch` = fish *and* meat. The back step picks "meat" (s06,
s13, s24, s38 in both final runs).

**Collisions.** `mba` is both the future particle and the word "should". Round trips of future sentences sometimes
come back as "should" (s13 on LM Studio in Phase 3, s14 and s40 on Ollama in Gate 3, s14 on
LM Studio and s40 on Ollama in the final runs). The parser flags these as
AMBIGUOUS, as designed; the LLM still has to guess.

**Providers.** The same model on LM Studio and Ollama gives the same quality within noise (RT, YV, E2 within a few
points; identical R@5). The two nomic embedding builds behave the same at the 0.80 threshold (22/30 correct matches
kept on each). Latency differs because the servers ran on different machines and under different load: the same Ollama setup
measured p50 7.9 s in Gate 3 and 3.3 s in the final run (section 3, last row).

## 8. Known limitations and open grammar questions

- **Polysemy across unrelated meanings:** `golch` = fish and meat. Fix options: give the back translation the forward
  sentence's chosen sense, or let the evaluation accept any sense of the same lexeme.
- **mba collision:** future particle vs "should". Needs a grammar decision (word order? context rule?) or acceptance
  that the LLM decides.
- **Possessive placement** is not documented in the grammar (`we-netsisk` for "the child's book" came back as a name).
- **Affix stacking order** is undocumented; the LLM decides.
- **`some`, `these`, `those`** have no dictionary entries (the team's `lexeme.source = 'supplement'` is meant for these;
  nothing loads supplement words yet).
- **Surface-similar vector matches:** devour → devastate. Embeddings match form as much as meaning; the 0.80 threshold
  only reduces it. Near-meanings pass (skyscraper → tower 0.83–0.85).
- **Spelling ambiguity:** 57 words spell `kh`, `nd`, `ng`, `mb`, `ts`, `ch` as letter pairs rather than single sounds;
  lookup tries spelling first and treats IPA as the truth.
- **Hyphenated output:** the model still writes `cha-khipkhe` sometimes; the parser copes, the output is not clean.
- **Draft test data:** `reference_sentences.json`, `oov_probes.json` and `threshold_negatives.json` are drafts.

## 9. Recommendations for the team's rebuild

**Keep:** the medallion pipeline shape (idempotent, checksum-skipping Bronze, one-transaction Silver, Spark Gold); one
vector per sense, keyed by model; exact match before vectors, MAX per lexeme, more-specific-word tie-break; concept-tag
groups; the rule-based target-language parser with collisions flagged; JSON output with one repair retry; YV and the
English-leak rate next to RT; `/health` per dependency and `/health/live` for the container; the runtime grammar SQL.

**Simplify:** Spark only earns its place with several languages (one language = one partition); a pandas Gold job
would do for one. The analytics star schema is more than one evaluation table needs.

**Traps to avoid:** tests without markers; database credentials vs an existing volume; `localhost` inside containers;
LangChain's embedding length check against local servers; trusting round trip alone; trusting spaCy lemmas for rare
words; comparing latency across different machines; `.local` hostnames from Python.

**Estimated effort per sprint (team of four, following this report):**

| Sprint | Scope | Estimate |
|---|---|---|
| 2 Storage | schema, parsers, loader, demo queries, tests | 3–4 days (the parsers are most of it; use `INGESTION_SPEC.txt` and these tests as the checklist) |
| 3 Processing | Bronze/Silver/Gold, Spark job, embed job | 2–3 days |
| 4 AI | registry, retrieval, prompt, adapters, evaluation harness | 4–5 days (threshold measurement and prompt iteration take the time) |
| 5 Integration | target-language parser, API, UI, compose, e2e, docs | 3–4 days |

## 10. Runbook

The full, current runbook is the [README](../../README.md). In short:

```bash
cp .env.example .env                 # set POSTGRES_PASSWORD; choose LLM_PROVIDER / EMBEDDING_PROVIDER (lmstudio | ollama)
# LM Studio: load openai/gpt-oss-20b + text-embedding-nomic-embed-text-v1.5, start the server (:1234)
# Ollama:    ollama pull gpt-oss:20b && ollama pull nomic-embed-text            (:11434)
docker compose up -d --build         # postgres → ingest (init_db + pipeline, exits 0) → app
curl -s localhost:8000/health        # every check ok
open http://localhost:8000           # web UI; API docs at /docs

docker compose run --rm app pytest -m "unit or db or spark"     # no LLM needed
docker compose run --rm app pytest -m "live or e2e"             # LLM server(s) + running stack
docker compose run --rm app python -m evaluation.run_eval --provider lmstudio --tag my-run
```

Your own Postgres (needs pgvector): set `POSTGRES_*`, `POSTGRES_DOCKER_HOST` and
`COMPOSE_FILE=docker-compose.yml:docker-compose.external-db.yml` in `.env`, then `docker compose up -d --build`.
LLM server on another machine: set `LMSTUDIO_DOCKER_BASE_URL` / `OLLAMA_DOCKER_BASE_URL` (and the host-side
`*_BASE_URL`) to its LAN address.
