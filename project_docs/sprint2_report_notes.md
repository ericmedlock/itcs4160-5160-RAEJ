# Sprint 2 report — items to include

Running list of decisions that must appear in the Sprint 2 project report.

## Gold-standard test set (SCRUM-93)

- **Possessive word position is a team convention, not part of the source grammar.**
  The possessive word goes *after* the noun: *al kigch* "my mother", *otnane o* "your children".
  - Why it was needed: the Yopowi data does not define it. `data/conlang/Yopowi.vulgar` has
    `possessiveOrder` and `determinerOrder` set to `random`, and `YopowiGrammar.html` is silent.
  - Who/how decided (Oct 15, 2026): Alec chose noun-first to match the documented
    adjectives-after-noun order. The opposite order is also defensible (postposition languages
    usually put the possessor first), so we document it as our choice.
  - Consequence: the same convention is given to the model as a team-supplied grammar note
    (SCRUM-122, Sprint 3), so
    the gold set doesn't penalize the model for something no source tells it. Sentences using it
    are tagged `possessive` and can be reported separately.
- **Checking:** each pair is checked by one other teammate (not two), due to limited time.
  Report the agreement rate (pairs accepted unchanged / total).
- **Status:** if the set isn't finished by the end of Sprint 2, report progress so far; the rest
  carries into Sprint 3.
- **Format change:** `words` is one object per Yopowi word in sentence order, with `gloss` (full
  dictionary entry) and `rule` as a list of grammar `rule_key`s. Full spec in SCRUM-93.

## Data fixes

- The derivation recipe for "feel (perceive, sense)" in `Yopowi.vulgar` used a comma where the
  dictionary uses semicolons; the original file was corrected (approved by team) rather than
  adding a parsing exception.

## Database technology evaluation

- **TypeDB for grammar rules: evaluated, not adopted.** Suggested by Dr. Cheng (Oct 15, 2026).
  Open this part of the report by thanking her for the suggestion, so it's clear we followed up.
  - Where TypeDB fits: rules-based NLP / rule-based machine translation (e.g. Apertium), where the
    system holds a formal model of the grammar (morphemes, affix slots, word classes, agreement)
    and computes translations by applying those rules. TypeDB's typed entities, relations and
    functions suit that well. Note: TypeDB 3.x replaced rules/automatic inference with explicitly
    called functions.
  - Why we didn't adopt it: our design never needs a formal, machine-executable grammar. Rules are
    stored as text in Postgres (JSONB), the relevant ones are retrieved per request, and the LLM
    applies them in context. That sidesteps the formal-encoding problem rather than solving it.
  - Honest trade-off: the LLM doesn't guarantee correct or consistent rule application; it can
    misapply or ignore rules. The round-trip evaluation and baseline-vs-RAG comparison measure
    that risk.
  - Practical reasons: a second database server adds setup for the professor, who runs the app on
    her own Postgres + Ollama; Yopowi's grammar is small and has gaps, leaving little for a
    reasoning engine to work with; schedule (Sprint 3 is the required Spark work).
  - Future work: if evaluation shows the LLM repeatedly gets grammar (e.g. affixes) wrong, TypeDB
    is the planned home for a rule-based layer that checks or generates morphology. Optional
    spike: model Yopowi's affix rules in TypeDB and compare.
