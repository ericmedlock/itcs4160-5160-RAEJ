# RAG translator evaluation · scrum122_before

- Story: SCRUM-113 · started 2026-11-04T16:00:48+00:00 · lang `yopowi`
- Gold set: `data/gold_set.json`, 25 sentences × 1 run(s)
- Model(s): lmstudio `openai/gpt-oss-20b` (temperature 0)
- Grammar format: `text` · prompt versions: `v1` (template_hash `16e7a56aa1a4`)
- SIMILARITY_THRESHOLD: 0.85 · fact_translation ids 184–208

## Results

| Metric | v1 |
|---|---|
| Word F1 (mean) | 0.749 |
| Exact match | 0.0% |
| Missing person prefix (share of person-marked verbs) | 32.1% |
| IPA in output | 0.0% |
| Word validity (output words in dictionary) | 93.9% |
| JSON valid on first reply | 100.0% |
| Consistency: identical across runs | n/a |
| Consistency: mean pairwise similarity | n/a |
| Recall@1 (synonym probes) | 0.0% |
| Recall@5 (synonym probes) | 0.0% |
| Latency median (ms) | 2,675 |
| Latency p95 (ms) | 18,400 |
| Tokens in (mean) | 1,840 |
| Tokens out (mean) | 351 |
| OOV words (retrieval misses) | 0 |
| [UNK:...] in outputs | 6 |
| Fallback results | 0 |
| Round trip | skipped: needs Yopowi -> English (SCRUM-112, Sprint 4) |

Word F1: F1 over normalized word multisets (lowercase, `.,?!` stripped) vs. gold `yo`, mean over all sentences and runs. Missing person prefix: the gold verb carries a VERB.PRESENT/PAST prefix and the output has the bare dictionary stem instead. Word validity counts a word as valid if it is a dictionary word, possibly with known affixes; the gold sentences themselves score 100.0%. Latency, tokens and OOV come from the fact_translation rows (SQL); a fallback before the LLM call writes no row. Recall@k uses the configured SIMILARITY_THRESHOLD and is the same for every prompt version.

![scrum122_before_word_f1.svg](scrum122_before_word_f1.svg)
![scrum122_before_latency.svg](scrum122_before_latency.svg)

## Comparison of prompt strategies

- lmstudio `openai/gpt-oss-20b`: one prompt version only; run with `--prompts v1,v2` to compare.
- Every result lists the dictionary words and grammar rules put in the prompt (`words_used`, `rules_used`), so each output can be traced in both versions.

## Where each prompt failed (lowest word F1, run 1)

**v1**

- gs-015 (F1 0.50): "My father should modify the old engine before winter." → `kigchkulka [UNK:should] akh yilb yolkh tsunw lilsmbok` (gold `Kulka kigch gemba akh yilb yolkh lils mbok tsunw.`)
- gs-025 (F1 0.56): "I will convince my brother to visit the museum with me." → `kid mba and kigch tsows elik nilkh lu kid` (gold `Kid mba chaand tsows kigch khist nilkh ndik kinkh.`)
- gs-009 (F1 0.57): "You can see the moon from the top of the hill." → `lus [UNK:can] gegch ndebsa kis [UNK:top] tsodyo` (gold `Lus tsekhol gegch ndebsa tsos wetsodyo kis.`)

## Limitations

- 25 gold sentences, English → Yopowi only; round trip skipped: needs Yopowi -> English (SCRUM-112, Sprint 4).
- Word F1 compares surface words, so a correct synonym or a different but valid word order scores lower.
- Word validity accepts any known affix on any dictionary word, so it catches invented words, not wrong inflections.
- Recall@k probes are a draft list (team review required) and measure retrieval only.
- Latency depends on the machine and server load at run time.

_Add the team's analysis (what worked, notable failures) above before attaching to the sprint report._
