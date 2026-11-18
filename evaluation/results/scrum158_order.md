# RAG translator evaluation · scrum158_order

- Story: SCRUM-113 · started 2026-11-15T22:04:45+00:00 · lang `yopowi`
- Gold set: `data/gold_set.json`, 25 sentences × 3 run(s)
- Model(s): lmstudio `openai/gpt-oss-20b` (temperature 0)
- Grammar format: `text` · prompt versions: `v1` (template_hash `16e7a56aa1a4`)
- SIMILARITY_THRESHOLD: 0.69 · fact_translation ids 880–954

## Results

| Metric | v1 |
|---|---|
| Word F1 (mean) | 0.775 |
| Exact match | 0.0% |
| chrF++ mean (min–max across runs), preliminary: n=25, one constructed language, one model | 55.83 (identical across 3 runs, temperature 0) |
| Correct words, order differs (not a validity judgement), preliminary | 3 / 75 (1 of 25 sentences) |
| Missing person prefix (share of person-marked verbs) | 17.9% |
| IPA in output | 0.0% |
| Word validity (output words in dictionary) | 94.6% |
| JSON valid on first reply | 100.0% |
| Consistency: identical across runs | 100.0% |
| Consistency: mean pairwise similarity | 1.000 |
| Recall@1 (synonym probes) | 20.0% |
| Recall@5 (synonym probes) | 20.0% |
| Latency median (ms) | 11,346 |
| Latency p95 (ms) | 18,108 |
| Tokens in (mean) | 1,177 |
| Tokens out (mean) | 408 |
| OOV words (retrieval misses) | 0 |
| [UNK:...] in outputs | 27 |
| Fallback results | 0 |
| Round trip | skipped: needs Yopowi -> English (SCRUM-112, Sprint 4) |

Word F1: F1 over normalized word multisets (lowercase, `.,?!` stripped) vs. gold `yo`, mean over all sentences and runs. Missing person prefix: the gold verb carries a VERB.PRESENT/PAST prefix and the output has the bare dictionary stem instead. Word validity counts a word as valid if it is a dictionary word, possibly with known affixes; the gold sentences themselves score 100.0%. Latency, tokens and OOV come from the fact_translation rows (SQL); a fallback before the LLM call writes no row. Recall@k uses the configured SIMILARITY_THRESHOLD and is the same for every prompt version.

![scrum158_order_word_f1.svg](scrum158_order_word_f1.svg)
![scrum158_order_latency.svg](scrum158_order_latency.svg)

## Comparison of prompt strategies

- lmstudio `openai/gpt-oss-20b`: one prompt version only; run with `--prompts v1,v2` to compare.
- Every result lists the dictionary words and grammar rules put in the prompt (`words_used`, `rules_used`), so each output can be traced in both versions.

## Where each prompt failed (lowest word F1, run 1)

**v1**

- gs-005 (F1 0.33): "Your children can sing a song before they go to bed." → `khug otna-ne [UNK:can] ucechts tsunw wo mbil ngahomb` (gold `Otnane o nakhol uchteots uchte ho nawo ngahomb mbil tsunw.`)
- gs-011 (F1 0.46): "I love the smell of rain at night." → `kid nogyi [UNK:smell] yaldi chu ye` (gold `Kid chainbudn wistilp yald hill ye chu.`)
- gs-008 (F1 0.62): "She would like a discount on that table." → `kankh inbudn akhuch hid [UNK:that] awch` (gold `Kankh gendets mbo akhuch tsedn awch hid.`)

## Limitations

- 25 gold sentences, English → Yopowi only; round trip skipped: needs Yopowi -> English (SCRUM-112, Sprint 4).
- Word F1 compares surface words, so a correct synonym or a different but valid word order scores lower.
- Word validity accepts any known affix on any dictionary word, so it catches invented words, not wrong inflections.
- Recall@k probes are a draft list (team review required) and measure retrieval only.
- Latency depends on the machine and server load at run time.

_Add the team's analysis (what worked, notable failures) above before attaching to the sprint report._
