# RAG translator evaluation · scrum136_before

- Story: SCRUM-113 · started 2026-11-15T21:28:44+00:00 · lang `yopowi`
- Gold set: `data/gold_set.json`, 25 sentences × 3 run(s)
- Model(s): lmstudio `openai/gpt-oss-20b` (temperature 0)
- Grammar format: `text` · prompt versions: `v1` (template_hash `16e7a56aa1a4`)
- SIMILARITY_THRESHOLD: 0.69 · fact_translation ids 723–797

## Results

| Metric | v1 |
|---|---|
| Word F1 (mean) | 0.748 |
| Exact match | 4.0% |
| Missing person prefix (share of person-marked verbs) | 21.4% |
| IPA in output | 0.0% |
| Word validity (output words in dictionary) | 92.0% |
| JSON valid on first reply | 100.0% |
| Consistency: identical across runs | 100.0% |
| Consistency: mean pairwise similarity | 1.000 |
| Recall@1 (synonym probes) | 20.0% |
| Recall@5 (synonym probes) | 20.0% |
| Latency median (ms) | 11,435 |
| Latency p95 (ms) | 20,213 |
| Tokens in (mean) | 2,067 |
| Tokens out (mean) | 415 |
| OOV words (retrieval misses) | 0 |
| [UNK:...] in outputs | 33 |
| Fallback results | 0 |
| Round trip | skipped: needs Yopowi -> English (SCRUM-112, Sprint 4) |

Word F1: F1 over normalized word multisets (lowercase, `.,?!` stripped) vs. gold `yo`, mean over all sentences and runs. Missing person prefix: the gold verb carries a VERB.PRESENT/PAST prefix and the output has the bare dictionary stem instead. Word validity counts a word as valid if it is a dictionary word, possibly with known affixes; the gold sentences themselves score 100.0%. Latency, tokens and OOV come from the fact_translation rows (SQL); a fallback before the LLM call writes no row. Recall@k uses the configured SIMILARITY_THRESHOLD and is the same for every prompt version.

![scrum136_before_word_f1.svg](scrum136_before_word_f1.svg)
![scrum136_before_latency.svg](scrum136_before_latency.svg)

## Comparison of prompt strategies

- lmstudio `openai/gpt-oss-20b`: one prompt version only; run with `--prompts v1,v2` to compare.
- Every result lists the dictionary words and grammar rules put in the prompt (`words_used`, `rules_used`), so each output can be traced in both versions.

## Where each prompt failed (lowest word F1, run 1)

**v1**

- gs-009 (F1 0.43): "You can see the moon from the top of the hill." → `lus tseg egch ndebsa kis [UNK:top] tsodyo` (gold `Lus tsekhol gegch ndebsa tsos wetsodyo kis.`)
- gs-005 (F1 0.53): "Your children can sing a song before they go to bed." → `khug otnan [UNK:can] uchteots tsunw ho na-wo mbil ngahomb.` (gold `Otnane o nakhol uchteots uchte ho nawo ngahomb mbil tsunw.`)
- gs-008 (F1 0.62): "She would like a discount on that table." → `kankh mbageinbudn akhuch hid awch [UNK:that]` (gold `Kankh gendets mbo akhuch tsedn awch hid.`)

## Limitations

- 25 gold sentences, English → Yopowi only; round trip skipped: needs Yopowi -> English (SCRUM-112, Sprint 4).
- Word F1 compares surface words, so a correct synonym or a different but valid word order scores lower.
- Word validity accepts any known affix on any dictionary word, so it catches invented words, not wrong inflections.
- Recall@k probes are a draft list (team review required) and measure retrieval only.
- Latency depends on the machine and server load at run time.

_Add the team's analysis (what worked, notable failures) above before attaching to the sprint report._
