# RAG translator evaluation · smoke

- Story: SCRUM-113 · started 2026-11-03T15:13:49+00:00 · lang `yopowi`
- Gold set: `data/gold_set.json`, 3 sentences × 1 run(s)
- Model(s): lmstudio `lmstudio` (temperature 0)
- Grammar format: `text` · prompt versions: `v1` (template_hash `16e7a56aa1a4`)
- SIMILARITY_THRESHOLD: 0.85 · fact_translation ids 11–13

## Results

| Metric | v1 |
|---|---|
| Word F1 (mean) | 0.749 |
| Exact match | 0.0% |
| Missing person prefix (share of person-marked verbs) | 33.3% |
| IPA in output | 0.0% |
| Word validity (output words in dictionary) | 96.0% |
| JSON valid on first reply | 100.0% |
| Consistency: identical across runs | n/a |
| Consistency: mean pairwise similarity | n/a |
| Recall@1 (synonym probes) | 0.0% |
| Recall@5 (synonym probes) | 0.0% |
| Latency median (ms) | 18,509 |
| Latency p95 (ms) | 21,106 |
| Tokens in (mean) | 1,839 |
| Tokens out (mean) | 549 |
| OOV words (retrieval misses) | 0 |
| [UNK:...] in outputs | 1 |
| Fallback results | 0 |
| Round trip | skipped: needs Yopowi -> English (SCRUM-112, Sprint 4) |

Word F1: F1 over normalized word multisets (lowercase, `.,?!` stripped) vs. gold `yo`, mean over all sentences and runs. Missing person prefix: the gold verb carries a VERB.PRESENT/PAST prefix and the output has the bare dictionary stem instead. Word validity counts a word as valid if it is a dictionary word, possibly with known affixes; the gold sentences themselves score 100.0%. Latency, tokens and OOV come from the fact_translation rows (SQL); a fallback before the LLM call writes no row. Recall@k uses the configured SIMILARITY_THRESHOLD and is the same for every prompt version.

![smoke_word_f1.svg](smoke_word_f1.svg)
![smoke_latency.svg](smoke_latency.svg)

## Comparison of prompt strategies

- lmstudio `openai/gpt-oss-20b`: one prompt version only; run with `--prompts v1,v2` to compare.
- Every result lists the dictionary words and grammar rules put in the prompt (`words_used`, `rules_used`), so each output can be traced in both versions.

## Where each prompt failed (lowest word F1, run 1)

**v1**

- gs-002 (F1 0.67): "The old man and his dog walk to the river every morning." → `chitn yolkh le wenohisu nal iws mbil khalcho tsewch tsunw` (gold `Chitn yolkh le nohisu ndi naliws khalcho mbil tsewch tsunw tsig.`)
- gs-003 (F1 0.71): "We should drink water after a long run in the sun." → `ni i-gakhku yald wokhi [UNK:run] chul ko numb` (gold `Ni imba gakhku yald yumbikhsa chul numb ko wokhi.`)
- gs-001 (F1 0.88): "My mother will buy a blue umbrella at the market." → `kigch al mba lub akhu ngolt chu khablodi` (gold `Al kigch mba gelub akhu ngolt khablodi chu.`)

## Limitations

- 3 gold sentences, English → Yopowi only; round trip skipped: needs Yopowi -> English (SCRUM-112, Sprint 4).
- Word F1 compares surface words, so a correct synonym or a different but valid word order scores lower.
- Word validity accepts any known affix on any dictionary word, so it catches invented words, not wrong inflections.
- Recall@k probes are a draft list (team review required) and measure retrieval only.
- Latency depends on the machine and server load at run time.

_Add the team's analysis (what worked, notable failures) above before attaching to the sprint report._
