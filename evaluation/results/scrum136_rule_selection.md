# SCRUM-136: per-sentence grammar rule selection (English → Yopowi)

Before: every rule except the collision notes (44) for every sentence. After: `grammar_concepts.select_rules`,
i.e. TYPOLOGY, ORTHOGRAPHY, the 14 derivation rules, plus the rules whose concept tags match the sentence.
Yopowi → English is unchanged (all 72 rules).

Both runs: `python -m evaluation.run_eval --prompts v1 --runs 3`, gold set gs-001..gs-025 × 3 runs, lmstudio
`openai/gpt-oss-20b`, temperature 0, grammar format `text`, `SIMILARITY_THRESHOLD` 0.69, the same settings as
`scrum133_rag_v1`. The baseline (`scrum136_before.*`) ran on the `eric` code just before the change (`b429b69`);
its prompt token counts match the SCRUM-133 run sentence for sentence, so it sent all 44 rules. The after run
(`scrum136_after.*`) ran on `4485efb`.

## Before / after

| Metric | Before (44 rules) | After (selected) |
|---|---|---|
| Word F1 (mean) | 0.748 | 0.763 |
| Recall@1 / Recall@5 (synonym probes) | 0.20 / 0.20 | 0.20 / 0.20 |
| Latency mean / median / p95 (ms) | 12,527 / 11,435 / 20,213 | 11,793 / 11,395 / 17,621 |
| Grammar rules per sentence | 44 | 19.7 on average (18 to 24) |
| Prompt tokens in (mean) | 2,067 | 1,178 |
| Tokens out (mean) | 415 | 390 |
| Exact match | 4.0% | 0.0% |
| Consistency: identical output in all 3 runs | 100% | 32% (8 of 25 sentences) |
| Fallbacks | 0 | 1 (gs-002 run 1, `retrieval_unavailable`) |
| `[UNK:...]` markers | 33 | 25 |
| Missing person prefix | 21.4% | 16.7% |

Rules per sentence after: from `evaluation/selected_rules.py`
(`scrum136_selected_rules.json`): its `selected` list per sentence plus the 16 rules every sentence gets
(TYPOLOGY, ORTHOGRAPHY, 14 derivations). The eval results don't record `rules_used` per call.

Rule counts shown in the evidence panel:

| Sentence | Before | After |
|---|---|---|
| "today was great" | 44 | 18 (TYPOLOGY, ORTHOGRAPHY, VERB.PAST.3SG, CONV.BE.PREDICATIVE_ADJ + 14 derivations) |
| gs-001 "My mother will buy a blue umbrella at the market." | 44 | 21 (adds POSS.DET.SET, CONV.POSS.ORDER, CONV.FUTURE.PERSON, VERB.FUTURE, VERB.PRESENT.3SG) |

## What changed

The prompt is about 43% smaller (2,067 → 1,178 tokens) and each sentence now gets about 20 rules instead of 44,
with no drop in word F1: 0.763 against the fresh baseline's 0.748. That +0.015 is the same size as the gap
between two runs with identical settings and code paths (SCRUM-133 0.761 vs. this baseline 0.748, 0.013), so
treat it as "no change", not an improvement. Latency is a little lower (p95 20.2 s → 17.6 s).

Two caveats about the after run:

- **Consistency fell from 100% to 32%.** Each sentence's prompt was the same size in all 3 runs (checked in
  `fact_translation`), and the selector made no LLM fallback call, so the prompts didn't change between runs; the
  model's output did. Three translations from the web UI ran on the same LM Studio during the after run
  (fact_translation ids 805, 810 and 830). Concurrent requests are a plausible cause; unverified.
- **The one fallback** (gs-002 run 1, `retrieval_unavailable`: database or embedding server error) counts as
  word F1 0 for that run. Its other two runs scored 0.86, the same as before.

### Sentences whose mean word F1 changed by more than 0.10

| Sentence | Before | After |
|---|---|---|
| gs-002 The old man and his dog walk to the river every morning. | 0.86 | 0.57 (one fallback run at 0; other runs 0.86) |
| gs-003 We should drink water after a long run in the sun. | 0.63 | 0.78 |
| gs-005 Your children can sing a song before they go to bed. | 0.53 | 0.40 |
| gs-007 They often sail a small boat near the horizon. | 1.00 | 0.77 |
| gs-009 You can see the moon from the top of the hill. | 0.43 | 0.71 |
| gs-011 I love the smell of rain at night. | 0.71 | 0.55 |
| gs-013 He could not find his key under the bed. | 0.62 | 0.84 |
| gs-016 They never drink whiskey on a school night. | 0.86 | 1.00 |
| gs-019 The doll and the puppet sit on a shelf in my room. | 0.67 | 0.78 |
| gs-020 You should soak the rice in water for an hour. | 0.67 | 0.80 |
| gs-021 Our dog will vanish if you open the gate. | 0.75 | 0.88 |
| gs-022 She will wake up early and walk to the beach. | 0.63 | 0.74 |
| gs-025 I will convince my brother to visit the museum with me. | 0.78 | 0.67 |

8 better, 5 worse (gs-002, gs-005, gs-007, gs-011, gs-025, counting gs-002's fallback). Nothing was tuned.

## Follow-ups (not done here)

- The 14 derivation rules are always sent (14 of the 18 rules for "today was great"). Selecting them only when a
  sentence needs a derived word is a possible next step.
- `selected_rules.py` reports 6 of 25 sentences with a missing or extra rule against the gold sentences'
  hand-written rules (`scrum136_selected_rules.json`).
- A rerun with nothing else using LM Studio would show whether the consistency drop comes from the concurrent requests.
