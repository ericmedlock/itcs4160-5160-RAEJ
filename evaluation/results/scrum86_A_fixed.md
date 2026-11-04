# RAG translator evaluation · scrum86_A_fixed

- Story: SCRUM-113 · started 2026-11-04T16:53:15+00:00 · lang `yopowi`
- Gold set: `data/gold_set.json`, 25 sentences × 3 run(s)
- Model(s): lmstudio `openai/gpt-oss-20b` (temperature 0)
- Grammar format: `text` · prompt versions: `v1` (template_hash `16e7a56aa1a4`)
- SIMILARITY_THRESHOLD: 0.85 · fact_translation ids 234–308

## Results

| Metric | v1 |
|---|---|
| Word F1 (mean) | 0.765 |
| Exact match | 0.0% |
| Missing person prefix (share of person-marked verbs) | 8.3% |
| IPA in output | 0.0% |
| Word validity (output words in dictionary) | 91.2% |
| JSON valid on first reply | 97.3% |
| Consistency: identical across runs | 80.0% |
| Consistency: mean pairwise similarity | 0.938 |
| Recall@1 (synonym probes) | 0.0% |
| Recall@5 (synonym probes) | 0.0% |
| Latency median (ms) | 3,647 |
| Latency p95 (ms) | 7,048 |
| Tokens in (mean) | 2,066 |
| Tokens out (mean) | 442 |
| OOV words (retrieval misses) | 0 |
| [UNK:...] in outputs | 22 |
| Fallback results | 2 |
| Round trip | skipped: needs Yopowi -> English (SCRUM-112, Sprint 4) |

Word F1: F1 over normalized word multisets (lowercase, `.,?!` stripped) vs. gold `yo`, mean over all sentences and runs. Missing person prefix: the gold verb carries a VERB.PRESENT/PAST prefix and the output has the bare dictionary stem instead. Word validity counts a word as valid if it is a dictionary word, possibly with known affixes; the gold sentences themselves score 100.0%. Latency, tokens and OOV come from the fact_translation rows (SQL); a fallback before the LLM call writes no row. Recall@k uses the configured SIMILARITY_THRESHOLD and is the same for every prompt version.

![scrum86_A_fixed_word_f1.svg](scrum86_A_fixed_word_f1.svg)
![scrum86_A_fixed_latency.svg](scrum86_A_fixed_latency.svg)

## Comparison of prompt strategies

- lmstudio `openai/gpt-oss-20b`: one prompt version only; run with `--prompts v1,v2` to compare.
- Every result lists the dictionary words and grammar rules put in the prompt (`words_used`, `rules_used`), so each output can be traced in both versions.

## Where each prompt failed (lowest word F1, run 1)

**v1**

- gs-012 (F1 0.00): "We will cook fish and rice for dinner tonight." → `llm_unavailable` (gold `Ni mba iheb golch le wong gisk li tsimb.`)
- gs-020 (F1 0.00): "You should soak the rice in water for an hour." → `llm_unavailable` (gold `Lus tsemba ahweb wong yald ko kug ndoll.`)
- gs-008 (F1 0.57): "She would like a discount on that table." → `kankh mba ge-inbudn akhuch hid [UNK:that] awch` (gold `Kankh gendets mbo akhuch tsedn awch hid.`)

## Limitations

- 25 gold sentences, English → Yopowi only; round trip skipped: needs Yopowi -> English (SCRUM-112, Sprint 4).
- Word F1 compares surface words, so a correct synonym or a different but valid word order scores lower.
- Word validity accepts any known affix on any dictionary word, so it catches invented words, not wrong inflections.
- Recall@k probes are a draft list (team review required) and measure retrieval only.
- Latency depends on the machine and server load at run time.

_Add the team's analysis (what worked, notable failures) above before attaching to the sprint report._
