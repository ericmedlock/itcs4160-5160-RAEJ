# SCRUM-136: per-sentence grammar rule selection (English → Yopowi)

**Result: no loss in quality, ~43% smaller prompts.** Word F1 0.775 with the selected rules against 0.748 with
every rule; prompt tokens 2,067 → 1,177 on average; about 20 rules per sentence instead of 44.

Before: every rule except the collision notes (44) for every sentence. After: `grammar_concepts.select_rules`,
i.e. TYPOLOGY, ORTHOGRAPHY, the 14 derivation rules, plus the rules whose concept tags match the sentence.
Yopowi → English is unchanged (all 72 rules).

All runs: `python -m evaluation.run_eval --prompts v1 --runs 3`, gold set gs-001..gs-025 × 3 runs, lmstudio
`openai/gpt-oss-20b`, temperature 0, grammar format `text`, `SIMILARITY_THRESHOLD` 0.69, the same settings as
`scrum133_rag_v1`.

- **Before** (`scrum136_before.*`): the `eric` code just before the change (`b429b69`). Its prompt token counts
  match the SCRUM-133 run sentence for sentence, so it sent all 44 rules.
- **After, clean rerun** (`scrum136_after_rerun.*`, headline result): `4485efb`, nothing else using LM Studio
  (the 75 eval rows are the only rows in its fact_translation range, ids 880–954).
- **After, first run** (`scrum136_after.*`): **contaminated** by 3 concurrent web UI requests to the same
  LM Studio (fact_translation ids 805, 810, 830). Kept as a record, not used for conclusions.

## Before / after (clean rerun)

| Metric | Before (44 rules) | After (selected rules) |
|---|---|---|
| Word F1 (mean) | 0.748 | 0.775 |
| Recall@1 / Recall@5 (synonym probes) | 0.20 / 0.20 | 0.20 / 0.20 |
| Latency mean / median / p95 (ms) | 12,527 / 11,435 / 20,213 | 12,120 / 11,346 / 18,108 |
| Grammar rules per sentence | 44 | 19.7 on average (18 to 24) |
| Prompt tokens in (mean) | 2,067 | 1,177 |
| Consistency: identical output in all 3 runs | 100% | 100% |
| Fallbacks | 0 | 0 |
| Exact match | 4.0% | 0.0% |
| `[UNK:...]` markers | 33 | 27 |

The +0.027 in word F1 is about twice the gap between two runs with identical settings (SCRUM-133 0.761 vs. this
baseline 0.748, 0.013), on one model and 25 sentences: read it as "no loss", not as a clear gain.

Rules per sentence after: from `evaluation/selected_rules.py` (`scrum136_selected_rules.json`): its `selected`
list per sentence plus the 16 rules every sentence gets (TYPOLOGY, ORTHOGRAPHY, 14 derivations). The eval results
don't record `rules_used` per call.

Rule counts shown in the evidence panel:

| Sentence | Before | After |
|---|---|---|
| "today was great" | 44 | 18 (TYPOLOGY, ORTHOGRAPHY, VERB.PAST.3SG, CONV.BE.PREDICATIVE_ADJ + 14 derivations) |
| gs-001 "My mother will buy a blue umbrella at the market." | 44 | 21 (adds POSS.DET.SET, CONV.POSS.ORDER, CONV.FUTURE.PERSON, VERB.FUTURE, VERB.PRESENT.3SG) |

### Sentences whose mean word F1 changed by more than 0.10 (clean rerun vs. before)

| Sentence | Before | After |
|---|---|---|
| gs-003 We should drink water after a long run in the sun. | 0.63 | 0.78 |
| gs-005 Your children can sing a song before they go to bed. | 0.53 | 0.33 |
| gs-007 They often sail a small boat near the horizon. | 1.00 | 0.77 |
| gs-009 You can see the moon from the top of the hill. | 0.43 | 0.71 |
| gs-011 I love the smell of rain at night. | 0.71 | 0.46 |
| gs-013 He could not find his key under the bed. | 0.62 | 0.86 |
| gs-015 My father should modify the old engine before winter. | 0.78 | 0.89 |
| gs-016 They never drink whiskey on a school night. | 0.86 | 1.00 |
| gs-019 The doll and the puppet sit on a shelf in my room. | 0.67 | 0.78 |
| gs-020 You should soak the rice in water for an hour. | 0.67 | 0.80 |
| gs-021 Our dog will vanish if you open the gate. | 0.75 | 0.88 |
| gs-022 She will wake up early and walk to the beach. | 0.63 | 0.80 |
| gs-025 I will convince my brother to visit the museum with me. | 0.78 | 0.67 |

9 better, 4 worse. The 4 worse sentences also dropped in the first after run, so they look like real effects of
the smaller rule set rather than noise. Nothing was tuned.

## First after run (contaminated, record only)

| Metric | Before | After, first run | After, clean rerun |
|---|---|---|---|
| Word F1 | 0.748 | 0.763 | 0.775 |
| Identical output in all 3 runs | 25/25 | 8/25 | 25/25 |
| Fallbacks | 0 | 1 (gs-002 run 1, `retrieval_unavailable`) | 0 |
| Prompt tokens in | 2,067 | 1,178 | 1,177 |
| Latency mean / p95 (ms) | 12,527 / 20,213 | 11,793 / 17,621 | 12,120 / 18,108 |
| Other requests during the run | none | 3 web UI translations | none |

In the first after run each sentence's prompt was the same size in all 3 runs, yet the outputs differed and one
call failed in retrieval. The clean rerun, with the same code and no concurrent requests, is back to 100%
identical output and no fallbacks, so the concurrent web UI requests caused the drop.

## Follow-ups (not done here)

- The 4 sentences that got worse. Against the gold sentences' hand-written rules
  (`scrum136_selected_rules.json`), none is missing a rule it needs; what they lost are rules the gold doesn't
  list (other tenses and persons):
  - gs-005: gets CONV.POSS.ORDER, NOUN.PLURAL, POSS.DET.SET, PRON.SET, VERB.PRESENT.3PL; nothing missing.
  - gs-007: gets only PRON.SET and VERB.PRESENT.3PL; nothing missing.
  - gs-011: nothing missing, but two extra rules (NOUN.POSSESSIVE, CONV.POSS.ORDER): "the smell of rain" is read
    as noun-of-noun possession.
  - gs-025: gets CONV.FUTURE.PERSON, CONV.POSS.ORDER, POSS.DET.SET, PRON.SET, VERB.FUTURE, VERB.PRESENT.1SG; nothing missing.
- The 14 derivation rules are always sent (14 of the 18 rules for "today was great"). Selecting them only when a
  sentence needs a derived word is a possible next step.
- `selected_rules.py` flags 6 of 25 sentences with a missing or extra rule (gs-009, gs-010, gs-011, gs-020, gs-021, gs-023).
- Process: don't use the web UI (or anything else on the same LM Studio) during an evaluation run.
