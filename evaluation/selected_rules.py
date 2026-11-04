"""Grammar rules select_rules() picks for each test sentence (SCRUM-86), for spot-checking.

For gs-001..gs-025 (data/gold_set.json) writes the selected rule keys,
whether the LLM fallback fired, and how the selection compares with the
gold sentence's hand-written `rules`, matched by meaning (the gold keys
are not grammar_rule.rule_key values; see GOLD_MEANING). "missing" =
needed by the gold but not selected; "extra" = selected but not needed
(the always-on rules aside). Also counts how many sentences got each rule.

    python -m evaluation.selected_rules [--out evaluation/results/scrum86_selected_rules.json]
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv

from app.controller.grammar_concepts import select_rules
from app.llm.client import get_llm_client

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "data/gold_set.json"
DEFAULT_OUT = ROOT / "evaluation/results/scrum86_selected_rules.json"
LANG = "yopowi"
ALWAYS = {"TYPOLOGY", "ORTHOGRAPHY"}  # plus every DER.* rule


def gold_meaning(key: str) -> set[str]:
    """grammar_rule keys a hand-written gold rule key stands for (empty: no rule needed or always on)."""
    if key.startswith(("VERB.PRESENT.", "VERB.PAST.")) or key == "NOUN.PLURAL":
        return {key}
    if key == "FUTURE.PARTICLE":
        return {"VERB.FUTURE", "CONV.FUTURE.PERSON"}
    if key.startswith("DET.POSS."):
        return {"POSS.DET.SET", "CONV.POSS.ORDER"}
    if key == "NOUN.POSSESSOR":
        return {"NOUN.POSSESSIVE", "CONV.POSS.ORDER"}
    if key.startswith("PRON."):
        return {"PRON.SET"}
    # DERIV.* -> always-on DER.*; WORD.ORDER.SVO, NO.ARTICLES, POSTPOSITION,
    # ADJ.POSTNOMINAL -> TYPOLOGY (always on); VERB.BARE, VERB.MODAL, ADV,
    # CONJ, DET, DEM, ... -> no grammar rule.
    return set()


class CountingLLM:
    """Counts fallback calls; reaches the real LLM only if one fires."""

    def __init__(self):
        self.calls = 0

    def generate(self, messages):
        self.calls += 1
        return get_llm_client().generate(messages)


def main(argv=None) -> dict:
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)

    rows, per_rule = [], Counter()
    for sentence in json.loads(GOLD.read_text(encoding="utf-8"))["sentences"][:25]:
        llm = CountingLLM()
        selected = {r.rule_key for r in select_rules(sentence["en"], LANG, llm=llm)}
        per_rule.update(selected)
        expected = set().union(*(gold_meaning(k) for k in sentence["rules"]))
        rows.append({
            "id": sentence["id"], "en": sentence["en"],
            "selected": sorted(k for k in selected if k not in ALWAYS and not k.startswith("DER.")),
            "llm_fallback": llm.calls > 0,
            "missing": sorted(expected - selected),
            "extra": sorted(selected - expected - ALWAYS - {k for k in selected if k.startswith("DER.")}),
        })
    report = {
        "story": "SCRUM-86",
        "note": "selected omits the always-on rules: TYPOLOGY, ORTHOGRAPHY and every DER.* rule.",
        "sentences": rows,
        "sentences_per_rule": dict(sorted(per_rule.items(), key=lambda kv: (-kv[1], kv[0]))),
    }
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {args.out}: {sum(r['llm_fallback'] for r in rows)} LLM fallbacks, "
          f"{sum(bool(r['missing'] or r['extra']) for r in rows)} sentences with a missing or extra rule")
    return report


if __name__ == "__main__":
    main()
