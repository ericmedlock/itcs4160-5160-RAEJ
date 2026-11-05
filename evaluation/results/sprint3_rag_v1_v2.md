# RAG translator evaluation · sprint3_rag_v1_v2

- Story: SCRUM-113 · started 2026-11-05T18:29:46+00:00 · lang `yopowi`
- Gold set: `data/gold_set.json`, 25 sentences × 3 run(s)
- Model(s): lmstudio `openai/gpt-oss-20b` (temperature 0)
- Grammar format: `text` · prompt versions: `v1` (template_hash `16e7a56aa1a4`), `v2` (template_hash `57fd7e39864d`)
- SIMILARITY_THRESHOLD: 0.69 · fact_translation ids 463–612

## Results

| Metric | v1 | v2 |
|---|---|---|
| Word F1 (mean) | 0.753 | 0.753 |
| Exact match | 0.0% | 4.0% |
| Missing person prefix (share of person-marked verbs) | 7.1% | 10.7% |
| IPA in output | 0.0% | 0.0% |
| Word validity (output words in dictionary) | 91.4% | 94.5% |
| JSON valid on first reply | 100.0% | 100.0% |
| Consistency: identical across runs | 100.0% | 100.0% |
| Consistency: mean pairwise similarity | 1.000 | 1.000 |
| Recall@1 (synonym probes) | 20.0% | 20.0% |
| Recall@5 (synonym probes) | 26.7% | 26.7% |
| Latency median (ms) | 2,939 | 2,651 |
| Latency p95 (ms) | 5,051 | 4,611 |
| Tokens in (mean) | 2,067 | 2,165 |
| Tokens out (mean) | 411 | 325 |
| OOV words (retrieval misses) | 0 | 0 |
| [UNK:...] in outputs | 30 | 21 |
| Fallback results | 0 | 0 |
| Round trip | skipped: needs Yopowi -> English (SCRUM-112, Sprint 4) | skipped: needs Yopowi -> English (SCRUM-112, Sprint 4) |

Word F1: F1 over normalized word multisets (lowercase, `.,?!` stripped) vs. gold `yo`, mean over all sentences and runs. Missing person prefix: the gold verb carries a VERB.PRESENT/PAST prefix and the output has the bare dictionary stem instead. Word validity counts a word as valid if it is a dictionary word, possibly with known affixes; the gold sentences themselves score 100.0%. Latency, tokens and OOV come from the fact_translation rows (SQL); a fallback before the LLM call writes no row. Recall@k uses the configured SIMILARITY_THRESHOLD and is the same for every prompt version.

![sprint3_rag_v1_v2_word_f1.svg](sprint3_rag_v1_v2_word_f1.svg)
![sprint3_rag_v1_v2_latency.svg](sprint3_rag_v1_v2_latency.svg)

## Comparison of prompt strategies

- Quality (word F1): v1 0.753, v2 0.753
- Consistency (identical across runs): v1 100.0%, v2 100.0%
- Auditability (JSON valid on first reply): v1 100.0%, v2 100.0%
- Cost (tokens in, mean): v1 2,067, v2 2,165
- Every result lists the dictionary words and grammar rules put in the prompt (`words_used`, `rules_used`), so each output can be traced in both versions.

## Where each prompt failed (lowest word F1, run 1)

**v1**

- gs-005 (F1 0.53): "Your children can sing a song before they go to bed." → `otna-ne khug nutcheteots uchte tsunw ho nawo mbil nghahomb` (gold `Otnane o nakhol uchteots uchte ho nawo ngahomb mbil tsunw.`)
- gs-017 (F1 0.53): "Each student will test the new equipment in the laboratory." → `[UNK:each] kak mba ge-hu adn ko [UNK:laboratory].` (gold `Albi kak mba gealb adn tsemb gulp ko.`)
- gs-019 (F1 0.56): "The doll and the puppet sit on a shelf in my room." → `otnad le [UNK:puppet] na-laws hid nossi ko gotn kigch` (gold `Ad le ad nalaws nossi hid khelka kigch ko.`)

**v2**

- gs-004 (F1 0.55): "I never eat salad for breakfast." → `Kid cha-khipkhe agu kud yust.` (gold `Kid ndins chakhipkhe agu yust li.`)
- gs-019 (F1 0.56): "The doll and the puppet sit on a shelf in my room." → `ad le [UNK:puppet] na-laws hid nosi ko gotn kigch.` (gold `Ad le ad nalaws nossi hid khelka kigch ko.`)
- gs-013 (F1 0.57): "He could not find his key under the bed." → `Wu hehatch yewtsig we isk ngahomb.` (gold `Wu nde helest hach yewtsig ndi ngahomb isk.`)

## Limitations

- 25 gold sentences, English → Yopowi only; round trip skipped: needs Yopowi -> English (SCRUM-112, Sprint 4).
- Word F1 compares surface words, so a correct synonym or a different but valid word order scores lower.
- Word validity accepts any known affix on any dictionary word, so it catches invented words, not wrong inflections.
- Recall@k probes are a draft list (team review required) and measure retrieval only.
- Latency depends on the machine and server load at run time.

## Team analysis

_Drafted by Claude Code from the run data; reviewed by: Eric Medlock, 2026-11-05._

**Setup.** SIMILARITY_THRESHOLD 0.69, recalibrated Nov 5: the Oct 15 value (0.85) kept no synonym probe after the embedding-text format change in 24c0fa6.

**v1 vs v2.** Word F1 ties at 0.753. v2 gets one sentence exact (gs-018, 4%), has fewer [UNK] markers (21 vs 30) and higher word validity (94.5% vs 91.4%), but more missing person prefixes (10.7% vs 7.1%). Both are 100% consistent across runs (temperature 0) and 100% valid JSON. v2 costs 98 more input tokens (+4.7%) but writes fewer output tokens (325 vs 411) and is faster (median 2.65 s vs 2.94 s). On this set, few-shot is cheap but brings no F1 gain.

**Failures.** v1: gs-017 `[UNK:each] kak mba ge-hu adn ko [UNK:laboratory].` (gold `Albi kak mba gealb adn tsemb gulp ko.`); gs-005 `otna-ne khug nutcheteots …` (gold `Otnane o nakhol uchteots …`). v2: gs-004 `Kid cha-khipkhe agu kud yust.` (gold `Kid ndins chakhipkhe agu yust li.`); gs-013 `Wu hehatch yewtsig we isk ngahomb.` (gold `Wu nde helest hach yewtsig ndi ngahomb isk.`). Recurring: affixes written with hyphens (10/25 v1 outputs, 5/25 v2, which word F1 scores as wrong words), modals left as [UNK] (can, should), possessive noun-first in only 5 of 11 sentences per run (both versions), dropped or reordered words.

**Retrieval.** Recall@1 20%, Recall@5 26.7%; 20 of 30 probes return no candidate at 0.69. Against scrum86_A_fixed v1 (threshold 0.85: exact-match retrieval only): F1 0.753 vs 0.786 in A's two clean runs; 22/25 outputs changed (7 better, 9 worse); possessive noun-first fell from 7 to 5. Working vector search did not raise F1 here. The SCRUM-122 and SCRUM-86 numbers were measured with vector search effectively off.

**Limitations.** 25 sentences, one model, temperature 0, English→Yopowi only, draft probe list, round trip skipped.
