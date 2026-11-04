# RAG translator evaluation · scrum86_B2_full_table

- Story: SCRUM-113 · started 2026-11-04T19:19:44+00:00 · lang `yopowi`
- Gold set: `data/gold_set.json`, 25 sentences × 3 run(s)
- Model(s): lmstudio `openai/gpt-oss-20b` (temperature 0)
- Grammar format: `text` · prompt versions: `v1` (template_hash `16e7a56aa1a4`)
- SIMILARITY_THRESHOLD: 0.85 · fact_translation ids 384–458

## Results

| Metric | v1 |
|---|---|
| Word F1 (mean) | 0.776 |
| Exact match | 4.0% |
| Missing person prefix (share of person-marked verbs) | 7.1% |
| IPA in output | 0.0% |
| Word validity (output words in dictionary) | 91.6% |
| JSON valid on first reply | 100.0% |
| Consistency: identical across runs | 40.0% |
| Consistency: mean pairwise similarity | 0.924 |
| Recall@1 (synonym probes) | 0.0% |
| Recall@5 (synonym probes) | 0.0% |
| Latency median (ms) | 3,556 |
| Latency p95 (ms) | 5,993 |
| Tokens in (mean) | 1,351 |
| Tokens out (mean) | 424 |
| OOV words (retrieval misses) | 0 |
| [UNK:...] in outputs | 25 |
| Fallback results | 0 |
| Round trip | skipped: needs Yopowi -> English (SCRUM-112, Sprint 4) |

Word F1: F1 over normalized word multisets (lowercase, `.,?!` stripped) vs. gold `yo`, mean over all sentences and runs. Missing person prefix: the gold verb carries a VERB.PRESENT/PAST prefix and the output has the bare dictionary stem instead. Word validity counts a word as valid if it is a dictionary word, possibly with known affixes; the gold sentences themselves score 100.0%. Latency, tokens and OOV come from the fact_translation rows (SQL); a fallback before the LLM call writes no row. Recall@k uses the configured SIMILARITY_THRESHOLD and is the same for every prompt version.

![scrum86_B2_full_table_word_f1.svg](scrum86_B2_full_table_word_f1.svg)
![scrum86_B2_full_table_latency.svg](scrum86_B2_full_table_latency.svg)

## Comparison of prompt strategies

- lmstudio `openai/gpt-oss-20b`: one prompt version only; run with `--prompts v1,v2` to compare.
- Every result lists the dictionary words and grammar rules put in the prompt (`words_used`, `rules_used`), so each output can be traced in both versions.

## Where each prompt failed (lowest word F1, run 1)

**v1**

- gs-011 (F1 0.53): "I love the smell of rain at night." → `kid cha-nogyi ledn hill yal d chu ye` (gold `Kid chainbudn wistilp yald hill ye chu.`)
- gs-008 (F1 0.57): "She would like a discount on that table." → `kankh [UNK:would] geinbudn akhuch hid [UNK:that] awch` (gold `Kankh gendets mbo akhuch tsedn awch hid.`)
- gs-015 (F1 0.59): "My father should modify the old engine before winter." → `kigch kulka geakh [UNK:should] yilb yolkh tsunw lilsmbok` (gold `Kulka kigch gemba akh yilb yolkh lils mbok tsunw.`)

## Limitations

- 25 gold sentences, English → Yopowi only; round trip skipped: needs Yopowi -> English (SCRUM-112, Sprint 4).
- Word F1 compares surface words, so a correct synonym or a different but valid word order scores lower.
- Word validity accepts any known affix on any dictionary word, so it catches invented words, not wrong inflections.
- Recall@k probes are a draft list (team review required) and measure retrieval only.
- Latency depends on the machine and server load at run time.

_Add the team's analysis (what worked, notable failures) above before attaching to the sprint report._
