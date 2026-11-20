# SCRUM-117: System evaluation (performance, robustness, usability)

Raw results: [system_eval.json](system_eval.json), produced by
[evaluation/system_eval.py](../../system_eval.py) (commands below).

**Setup (2026-11-19):** the Docker Compose stack (`postgres` + `python-app`) on
a Windows 11 laptop; LLM `openai/gpt-oss-20b` and embeddings
`text-embedding-nomic-embed-text-v1.5` on the team's LM Studio server, reached
over Tailscale. Database: 3,037 lexemes, 4,424 senses (4,402 with vectors),
72 grammar rules. Direction English → Yopowi, RAG mode, prompt v1.

## 1. Performance

The 25 gold-set sentences (`data/gold_set.json`) sent one at a time through
`POST /api/translate` over HTTP, 1 run. The per-stage times come from the new
`timings_ms` field of the response.

| | Median (ms) | p95 (ms) | Share of median |
|---|---:|---:|---:|
| **End to end (client)** | **13,057** | **18,979** | 100% |
| Server `latency_ms` | 13,021 | 18,938 | |
| parse (spaCy) | 6.6 | 15.0 | 0.05% |
| retrieval (word lookup + grammar-rule selection) | 68.8 | 96.9 | 0.5% |
| prompt (building it) | 13.1 | 19.2 | 0.1% |
| **llm** (the model call, retries included) | **12,891** | **18,850** | **98.7%** |

- 25 of 25 calls translated (no fallbacks, no errors).
- **Bottleneck: the LLM call**, as expected: about 99% of the time. Parse,
  retrieval and prompt together take under 0.1 s. Faster answers need a faster
  model or server, not changes to retrieval.
- Fastest and slowest sentences: "They often sail a small boat near the
  horizon." 8.1 s; "She will wake up early and walk to the beach." 19.5 s.
- The ~40 ms between client and server times is HTTP and JSON overhead.

### Retrieval at 10× the data

The database copied into a throwaway database (`CREATE DATABASE … TEMPLATE`),
every lexeme, sense and vector cloned to 10×, the retrieval stage timed for the
25 sentences before and after the clone, then the throwaway database dropped.

| | Lexemes | Senses | Vectors | Retrieval median (ms) | p95 (ms) |
|---|---:|---:|---:|---:|---:|
| 1× | 3,037 | 4,424 | 4,402 | 102.6 | 114.1 |
| 10× | 30,370 | 44,240 | 44,020 | 107.1 | 118.7 |

10× the data costs **+4%** retrieval time (+4.5 ms): the B-tree indexes
(spelling, gloss) and the HNSW vector index keep lookups nearly flat. Even at
10×, retrieval stays under 1% of a translation. (These times are higher than in
the table above because they're measured in a separate process; compare 1× with
10× only.)

## 2. Robustness

Each case run once against the running stack. "Crash" means no response, or a
500 from an unhandled exception.

| Case | How | HTTP | Behavior | Crash? |
|---|---|---:|---|---|
| LM Studio down | second app container with `LLM_BASE_URL` on an unused port | 503 | `"LLM server unreachable (lmstudio)"`, in 1.6 s; `/health` `degraded`, `llm: false` | No |
| Wrong API key | second app container with a wrong `LLM_API_KEY` | 503 | `"LLM server unreachable (lmstudio)"`; `/health` `degraded`, `llm: false` | No (misleading message, see below) |
| Postgres down | `docker compose stop postgres` | 503 | `"Database unavailable"`, in 3.1 s; `/health` `degraded`, `postgres: false`. After `docker compose start postgres`, translations worked again with no app restart | No |
| Empty input | `"text": ""` | 422 | Validation error: "String should have at least 1 character" | No |
| 2,000-character input | 2,000 chars of English | 422 | Validation error: "String should have at most 500 characters" (the API's limit) | No |
| Only unknown words | "Blorf snazzles the quimbly frotz." | 200 | `[UNK:Blorf] [UNK:snazzles] [UNK:quimbly] [UNK:frotz]`; all four listed in `unknown_words`; no invented words; 9.5 s | No |

**No crashes found, so no bugs filed.** One finding that isn't a crash:
**a wrong API key reports "LLM server unreachable"**, the same message as a
server that is down, so the user is sent looking for the wrong problem.

## 3. Usability

**To be run:** 3–5 people outside the team, at <http://localhost:8000/>, one at
a time, with no help beyond the task sheet.

**Task sheet**

1. Translate *I never eat salad for breakfast.* into Yopowi.
2. Translate *We will cook fish and rice for dinner tonight.* into Yopowi.
3. Translate *I love the smell of rain at night.* into Yopowi.
4. For sentence 3, write down which English words the app couldn't translate
   (in our run: *smell* and *of*).
5. Rate the page from 1 (poor) to 5 (excellent) for **clarity** (could you tell
   what to do and what the result means?) and **usefulness** (would you use it
   to translate into Yopowi?).

Record the time from opening the page to finishing step 4, and anything the
person hesitated over or asked about.

| # | Time (min:s) | Found the unknown words? | Confusion points | Clarity (1–5) | Usefulness (1–5) |
|---|---|---|---|---|---|
| 1 | | | | | |
| 2 | | | | | |
| 3 | | | | | |
| 4 | | | | | |
| 5 | | | | | |

**Summary:** to be written after the sessions (median time, mean ratings,
most common confusion points).

## How to rerun

From the repo root, with the stack up (`docker compose up -d`):

```
docker compose run --rm --no-deps -v "${PWD}:/srv" -w /srv python-app python -m evaluation.system_eval perf
docker compose run --rm --no-deps -v "${PWD}:/srv" -w /srv python-app python -m evaluation.system_eval robustness
docker compose stop python-app
docker compose run --rm --no-deps -v "${PWD}:/srv" -w /srv python-app python -m evaluation.system_eval scale
docker compose start python-app
```

The LLM-down, wrong-key and Postgres-down cases: break the dependency (see the
`system_eval.py` docstring), then run `robustness --case llm_down | wrong_key |
postgres_down --note "<how>"`.
