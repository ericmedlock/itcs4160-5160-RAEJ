# Evidence panel in use (SCRUM-137/138, with SCRUM-136 rule selection)

Taken 2026-11-15 on the `eric` branch (`f78d7e0`), app at localhost:8000 (lmstudio `openai/gpt-oss-20b`).
Headless Chrome, 1280×900 window at 125% scale, real typing and clicks; the results are what the app returned.

- `01_detect_english.png`: "today was great" typed, not translated yet. The live language check says
  "Detected: English (2 of 3 words)" and the toggle is on English → Yopowi.
- `02_today_was_great_summary.png`: after Translate. Translation **ndik heb kha**. Summary: 4 words retrieved,
  18 grammar rules given to the model, 1 unknown word, 3.2 s. Yellow badge "1 unknown word (from lookup or flagged
  by the model)": the unknown word is "be", flagged by the model, not a lookup miss. The table shows "was" as
  skipped (by design); "today" and "great" are exact matches.
- `03_rules_expanded.png`: the 18 rules expanded, scrolled to the end of the list: Vulgar Lang grammar cards (the
  last derivation rules and VERB.PAST.3SG) and the one Team convention card (CONV.BE.PREDICATIVE_ADJ). The
  "Grammar rules given to the model (18)" heading is above this crop.
- `04_gs001_gold_comparison.png`: gold sentence gs-001, translated, with the gold comparison open. Translation
  **al kigch mba ge-lub akhu ngolt chu khablodi**. Summary: 8 words retrieved, 21 grammar rules given to the model,
  0 unknown words, 3.0 s. The lookup table shows "blue" as exact match → ngolt. Gold reference: "Al kigch mba gelub
  akhu ngolt khablodi chu.", with its word table (English, Yopowi, gloss, rule).
- `05_detect_yopowi_flip.png`: the gs-001 Yopowi sentence typed, not translated yet. The toggle has switched to
  Yopowi → English by itself; "Detected: Yopowi (7 of 8 words)".
- `06_yopowi_translation.png`: after Translate (Yopowi → English, preliminary). Translation **My mother should
  [UNK:gelub] a black umbrella at the market.** Summary: 9 words retrieved, 72 grammar rules given to the model
  (this direction still gets every rule), 1 unknown word ("gelub"), 3.7 s. The gold button appears because the
  sentence is gs-001.

Differences from the plan: in 04 this run's translation includes "ngolt" (in earlier runs the model left "blue"
out); 02 shows the yellow badge because the model flagged "be". No `07_typing.gif` (skipped).
