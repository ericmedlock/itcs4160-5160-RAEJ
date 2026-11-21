# Full-context vs. RAG evaluation · scrum127_smoke

- Story: SCRUM-113, SCRUM-127 · started 2026-11-20T16:58:26+00:00 · lang `yopowi`
- Gold set: `data/gold_set.json`, 1 sentences × 1 run(s)
- Model(s): lmstudio `openai/gpt-oss-20b` (temperature 0)
- Grammar format: `text` · prompt versions: `v1` (template_hash `16e7a56aa1a4`)
- SIMILARITY_THRESHOLD: 0.69 · fact_translation ids 967–967
- Modes: `full` · prompt caching: unknown (as configured on the server; recorded, not measured)

## Results

| Metric | v1 |
|---|---|
| Word F1 (mean) | 0.500 |
| Exact match | 0.0% |
| chrF++ mean (min–max across runs), preliminary: n=1, one constructed language, one model | 33.03 (identical across 1 runs, temperature 0) |
| Correct words, order differs (not a validity judgement), preliminary | 0 / 1 (0 of 1 sentences) |
| Missing person prefix (share of person-marked verbs) | 0.0% |
| IPA in output | 0.0% |
| Word validity (output words in dictionary) | 100.0% |
| JSON valid on first reply | 100.0% |
| Consistency: identical across runs | n/a |
| Consistency: mean pairwise similarity | n/a |
| Recall@1 (synonym probes) | n/a |
| Recall@5 (synonym probes) | n/a |
| Latency median (ms) | 25,468 |
| Latency p95 (ms) | 25,468 |
| Tokens in (mean) | 27,508 |
| Tokens out (mean) | 441 |
| OOV words (retrieval misses) | 0 |
| [UNK:...] in outputs | 3 |
| Fallback results | 0 |
| Round trip | skipped: needs Yopowi -> English (SCRUM-112, Sprint 4) |

Word F1: F1 over normalized word multisets (lowercase, `.,?!` stripped) vs. gold `yo`, mean over all sentences and runs. Missing person prefix: the gold verb carries a VERB.PRESENT/PAST prefix and the output has the bare dictionary stem instead. Word validity counts a word as valid if it is a dictionary word, possibly with known affixes; the gold sentences themselves score 100.0%. Latency, tokens and OOV come from the fact_translation rows (SQL); a fallback before the LLM call writes no row. Recall@k uses the configured SIMILARITY_THRESHOLD and is the same for every prompt version.

![scrum127_smoke_word_f1.svg](scrum127_smoke_word_f1.svg)
![scrum127_smoke_latency.svg](scrum127_smoke_latency.svg)

## Comparison of prompt strategies

- lmstudio `openai/gpt-oss-20b`: one prompt version only; run with `--prompts v1,v2` to compare.
- Every result lists the dictionary words and grammar rules put in the prompt (`words_used`, `rules_used`), so each output can be traced in both versions.

## Where each prompt failed (lowest word F1, run 1)

**v1**

- gs-001 (F1 0.50): "My mother will buy a blue umbrella at the market." → `al kigch mba cha [UNK:buy] akhu [UNK:at] [UNK:market]` (gold `Al kigch mba gelub akhu ngolt khablodi chu.`)

## Limitations

- 1 gold sentences, English → Yopowi only; round trip skipped: needs Yopowi -> English (SCRUM-112, Sprint 4).
- Word F1 compares surface words, so a correct synonym or a different but valid word order scores lower.
- Word validity accepts any known affix on any dictionary word, so it catches invented words, not wrong inflections.
- Recall@k probes are a draft list (team review required) and measure retrieval only.
- Latency depends on the machine and server load at run time.

_Add the team's analysis (what worked, notable failures) above before attaching to the sprint report._
