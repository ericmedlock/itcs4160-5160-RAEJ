# RAG translator evaluation · scrum133_rag_v1

- Story: SCRUM-113 · started 2026-11-11T14:50:20+00:00 · lang `yopowi`
- Gold set: `data/gold_set.json`, 25 sentences × 3 run(s)
- Model(s): lmstudio `openai/gpt-oss-20b` (temperature 0)
- Grammar format: `text` · prompt versions: `v1` (template_hash `16e7a56aa1a4`)
- SIMILARITY_THRESHOLD: 0.69 · fact_translation ids 628–702

## Results

| Metric | v1 |
|---|---|
| Word F1 (mean) | 0.761 |
| Exact match | 0.0% |
| Missing person prefix (share of person-marked verbs) | 10.7% |
| IPA in output | 0.0% |
| Word validity (output words in dictionary) | 92.4% |
| JSON valid on first reply | 100.0% |
| Consistency: identical across runs | 100.0% |
| Consistency: mean pairwise similarity | 1.000 |
| Recall@1 (synonym probes) | 20.0% |
| Recall@5 (synonym probes) | 20.0% |
| Latency median (ms) | 11,727 |
| Latency p95 (ms) | 20,495 |
| Tokens in (mean) | 2,067 |
| Tokens out (mean) | 430 |
| OOV words (retrieval misses) | 0 |
| [UNK:...] in outputs | 30 |
| Fallback results | 0 |
| Round trip | skipped: needs Yopowi -> English (SCRUM-112, Sprint 4) |

Word F1: F1 over normalized word multisets (lowercase, `.,?!` stripped) vs. gold `yo`, mean over all sentences and runs. Missing person prefix: the gold verb carries a VERB.PRESENT/PAST prefix and the output has the bare dictionary stem instead. Word validity counts a word as valid if it is a dictionary word, possibly with known affixes; the gold sentences themselves score 100.0%. Latency, tokens and OOV come from the fact_translation rows (SQL); a fallback before the LLM call writes no row. Recall@k uses the configured SIMILARITY_THRESHOLD and is the same for every prompt version.

![scrum133_rag_v1_word_f1.svg](scrum133_rag_v1_word_f1.svg)
![scrum133_rag_v1_latency.svg](scrum133_rag_v1_latency.svg)

## Comparison of prompt strategies

- lmstudio `openai/gpt-oss-20b`: one prompt version only; run with `--prompts v1,v2` to compare.
- Every result lists the dictionary words and grammar rules put in the prompt (`words_used`, `rules_used`), so each output can be traced in both versions.

## Where each prompt failed (lowest word F1, run 1)

**v1**

- gs-009 (F1 0.43): "You can see the moon from the top of the hill." → `lus tsegéch ndebsa kis [UNK:top] hill tsodyo` (gold `Lus tsekhol gegch ndebsa tsos wetsodyo kis.`)
- gs-005 (F1 0.50): "Your children can sing a song before they go to bed." → `otna-ne khug [UNK:can] n-uchteots uchte tsunw ho wo mbil ngahomb` (gold `Otnane o nakhol uchteots uchte ho nawo ngahomb mbil tsunw.`)
- gs-015 (F1 0.59): "My father should modify the old engine before winter." → `kulkakigch mba ge-akh yilb yolkh tsunw lils mbok` (gold `Kulka kigch gemba akh yilb yolkh lils mbok tsunw.`)

## Limitations

- 25 gold sentences, English → Yopowi only; round trip skipped: needs Yopowi -> English (SCRUM-112, Sprint 4).
- Word F1 compares surface words, so a correct synonym or a different but valid word order scores lower.
- Word validity accepts any known affix on any dictionary word, so it catches invented words, not wrong inflections.
- Recall@k probes are a draft list (team review required) and measure retrieval only.
- Latency depends on the machine and server load at run time.

_Add the team's analysis (what worked, notable failures) above before attaching to the sprint report._
