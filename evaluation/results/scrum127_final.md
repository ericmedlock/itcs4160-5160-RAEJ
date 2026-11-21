# Full-context vs. RAG evaluation · scrum127_final

- Story: SCRUM-113, SCRUM-127 · started 2026-11-20T16:59:17+00:00 · lang `yopowi`
- Gold set: `data/gold_set.json`, 25 sentences × 3 run(s)
- Model(s): lmstudio `openai/gpt-oss-20b` (temperature 0)
- Grammar format: `text` · prompt versions: `v1` (template_hash `16e7a56aa1a4`), `v1` (template_hash `16e7a56aa1a4`)
- SIMILARITY_THRESHOLD: 0.69 · fact_translation ids 968–1117
- Modes: `full`, `rag` · prompt caching: unknown (as configured on the server; recorded, not measured)

## Results

| Metric | full · v1 | rag · v1 |
|---|---|---|
| Word F1 (mean) | 0.278 | 0.775 |
| Exact match | 0.0% | 4.0% |
| chrF++ mean (min–max across runs), preliminary: n=25, one constructed language, one model | 18.65 (identical across 3 runs, temperature 0) | 56.92 (56.53–57.11) |
| Correct words, order differs (not a validity judgement), preliminary | 0 / 75 (0 of 25 sentences) | 6 / 75 (2 of 25 sentences) |
| Missing person prefix (share of person-marked verbs) | 17.9% | 13.1% |
| IPA in output | 0.0% | 0.0% |
| Word validity (output words in dictionary) | 61.6% | 94.9% |
| JSON valid on first reply | 100.0% | 100.0% |
| Consistency: identical across runs | 100.0% | 40.0% |
| Consistency: mean pairwise similarity | 1.000 | 0.930 |
| Recall@1 (synonym probes) | n/a | 20.0% |
| Recall@5 (synonym probes) | n/a | 20.0% |
| Latency median (ms) | 9,660 | 2,835 |
| Latency p95 (ms) | 43,760 | 4,335 |
| Tokens in (mean) | 27,508 | 1,177 |
| Tokens out (mean) | 449 | 382 |
| OOV words (retrieval misses) | 0 | 0 |
| [UNK:...] in outputs | 279 | 28 |
| Fallback results | 0 | 0 |
| Round trip | skipped: needs Yopowi -> English (SCRUM-112, Sprint 4) | skipped: needs Yopowi -> English (SCRUM-112, Sprint 4) |

Word F1: F1 over normalized word multisets (lowercase, `.,?!` stripped) vs. gold `yo`, mean over all sentences and runs. Missing person prefix: the gold verb carries a VERB.PRESENT/PAST prefix and the output has the bare dictionary stem instead. Word validity counts a word as valid if it is a dictionary word, possibly with known affixes; the gold sentences themselves score 100.0%. Latency, tokens and OOV come from the fact_translation rows (SQL); a fallback before the LLM call writes no row. Recall@k uses the configured SIMILARITY_THRESHOLD and is the same for every prompt version.

![scrum127_final_word_f1.svg](scrum127_final_word_f1.svg)
![scrum127_final_latency.svg](scrum127_final_latency.svg)

## Full context vs. RAG: lmstudio `openai/gpt-oss-20b`, prompt v1

| Metric | RAG | Full context | Full ÷ RAG |
|---|---|---|---|
| Word F1 (mean) | 0.775 | 0.278 |  |
| Exact match | 4.0% | 0.0% |  |
| chrF++ (mean across runs) | 56.92 | 18.65 |  |
| Latency median (ms) | 2,835 | 9,660 | 3.4× |
| Latency p95 (ms) | 4,335 | 43,760 | 10.1× |
| Tokens in (mean) | 1,177 | 27,508 | 23.4× |
| Tokens out (mean) | 382 | 449 | 1.2× |

## Comparison of prompt strategies

- lmstudio `openai/gpt-oss-20b` (full): one prompt version only; run with `--prompts v1,v2` to compare.
- lmstudio `openai/gpt-oss-20b` (rag): one prompt version only; run with `--prompts v1,v2` to compare.
- Every result lists the dictionary words and grammar rules put in the prompt (`words_used`, `rules_used`), so each output can be traced in both versions.

## Where each prompt failed (lowest word F1, run 1)

**full · v1**

- gs-014 (F1 0.00): "The politician will speak to the crowd tomorrow." → `[UNK:politician] [UNK:will] [UNK:speak] to the [UNK:crowd] [UNK:tomorrow].` (gold `Atilch mba gekog kunas mbil khutn.`)
- gs-002 (F1 0.10): "The old man and his dog walk to the river every morning." → `[UNK:old] [UNK:man] le dog his na[UNK:walk] [UNK:to] [UNK:river] [UNK:every] [UNK:morning]` (gold `Chitn yolkh le nohisu ndi naliws khalcho mbil tsewch tsunw tsig.`)
- gs-006 (F1 0.11): "The bee will land on a red flower in our garden." → `[UNK:bee] mba [UNK:land] [UNK:on] [UNK:red] [UNK:flower] [UNK:in] [UNK:our] [UNK:garden].` (gold `Amb mba getsad chiba ndikhu hid ngepkha lo ko.`)

**rag · v1**

- gs-023 (F1 0.50): "We can supply food and clothing for the poor." → `ni [UNK:can] lus anw apa li kik` (gold `Ni ikhol akak anw le apa otnakehiwch kik kud.`)
- gs-005 (F1 0.53): "Your children can sing a song before they go to bed." → `otna-ne khug [UNK:can] uchteots uchte tsunw ho wo ngahomb` (gold `Otnane o nakhol uchteots uchte ho nawo ngahomb mbil tsunw.`)
- gs-011 (F1 0.53): "I love the smell of rain at night." → `kid nogyi [UNK:smell] hill yal d chu ye` (gold `Kid chainbudn wistilp yald hill ye chu.`)

## Limitations

- 25 gold sentences, English → Yopowi only; round trip skipped: needs Yopowi -> English (SCRUM-112, Sprint 4).
- Word F1 compares surface words, so a correct synonym or a different but valid word order scores lower.
- Word validity accepts any known affix on any dictionary word, so it catches invented words, not wrong inflections.
- Recall@k probes are a draft list (team review required) and measure retrieval only.
- Latency depends on the machine and server load at run time.

_Add the team's analysis (what worked, notable failures) above before attaching to the sprint report._
