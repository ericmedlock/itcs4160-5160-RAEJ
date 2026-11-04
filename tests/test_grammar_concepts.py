"""Tests for app.controller.grammar_concepts (SCRUM-86); no DB, fake LLM.

Sentences are made up; none comes from the gold test set (gs-001..gs-025).
The fake rule table copies the real Yopowi rule keys and concept_tags.
"""

import pytest

from app.controller import grammar_concepts
from app.llm.base import LLMError, LLMReply
from app.models.schemas import GrammarRule

PERSONS = ("1sg", "2sg", "3sg", "1pl", "2pl", "3pl")
DERIVATIONS = ("act.of", "adverb", "aug", "dim", "doer", "having.quality.of", "noun.to.verb", "place.of",
               "product.of", "quality.of.being", "relating.to", "result.of.doing", "tending.to", "to.make")
TAGS = {
    **{f"VERB.{t.upper()}.{p.upper()}": ["verb", t, p, "agreement"] for t in ("past", "present") for p in PERSONS},
    **{f"DER.{d.upper()}": ["derivation", d] for d in DERIVATIONS},
    "VERB.FUTURE": ["verb", "future"], "VERB.PROGRESSIVE": ["verb", "progressive"],
    "VERB.PERFECT": ["verb", "perfect"], "VERB.PASSIVE": ["verb", "passive"],
    "VERB.IMPERATIVE": ["verb", "imperative"], "VERB.QUESTION": ["verb", "question"],
    "NOUN.PLURAL": ["noun", "plural"], "NOUN.POSSESSIVE": ["noun", "possessive"],
    "ADJ.COMPARATIVE": ["adj", "comparative"], "ADJ.SUPERLATIVE": ["adj", "superlative"],
    "POSS.DET.SET": ["possessive", "determiner"], "PRON.SET": ["pronoun"],
    "TYPOLOGY": ["typology"], "ORTHOGRAPHY": ["orthography"], "COLLISION.X": ["collision"],
    "CONV.POSS.ORDER": ["possessive", "word_order", "convention"],
    "CONV.FUTURE.PERSON": ["verb", "future", "convention"],
    "CONV.BE.PREDICATIVE_ADJ": ["verb", "be", "adj", "convention"],
    "CONV.VERB.PREFIX_ORDER": ["verb", "question", "convention"],
}
KIND = {"TYPOLOGY": "typology", "ORTHOGRAPHY": "orthography", "COLLISION.X": "collision"}
RULES = [GrammarRule(rule_key=k, kind=KIND.get(k, "convention" if k.startswith("CONV.") else "affix"),
                     concept_tags=t, doc={}, source_hash="x") for k, t in TAGS.items()]


class NoLLM:
    """Fails the test if the fallback reaches the LLM."""

    def generate(self, messages):
        raise AssertionError("the LLM fallback fired on an unambiguous sentence")


class FakeLLM:
    def __init__(self, text=None, error=None):
        self.text, self.error, self.calls = text, error, []

    def generate(self, messages):
        self.calls.append(messages)
        if self.error:
            raise self.error
        return LLMReply(text=self.text, model="fake")


@pytest.fixture(autouse=True)
def fake_grammar(monkeypatch):
    service = grammar_concepts.grammar_service
    monkeypatch.setattr(service, "get_rules_by_kind", lambda kind, lang: [r for r in RULES if r.kind == kind])
    monkeypatch.setattr(service, "get_grammar_rules",
                        lambda tags, lang: [r for r in RULES if set(tags) <= set(r.concept_tags)])
    monkeypatch.setattr(service, "get_all_rules", lambda lang: RULES)


def keys(text, llm=None):
    return {r.rule_key for r in grammar_concepts.select_rules(text, "yopowi", llm=llm or NoLLM())}


@pytest.mark.parametrize("text, expected", [
    ("I ate.", {"VERB.PAST.1SG"}),
    ("the dogs", {"NOUN.PLURAL"}),
    ("she will run", {"VERB.FUTURE", "VERB.PRESENT.3SG", "CONV.FUTURE.PERSON"}),
    ("is the cat bigger?", {"VERB.QUESTION", "ADJ.COMPARATIVE", "CONV.VERB.PREFIX_ORDER"}),
    ("Their goat sleeps in the barn.", {"POSS.DET.SET", "CONV.POSS.ORDER", "VERB.PRESENT.3SG"}),
    ("The farmer's kettles are hot.", {"NOUN.POSSESSIVE", "CONV.POSS.ORDER", "CONV.BE.PREDICATIVE_ADJ",
                                       "VERB.PRESENT.3PL", "NOUN.PLURAL"}),
])
def test_example_sentences_select_their_rules(text, expected):
    assert expected <= keys(text)


@pytest.mark.parametrize("text", ["I ate.", "the dogs", "she will run", "is the cat bigger?",
                                  "Their goat sleeps in the barn."])
def test_typology_orthography_and_derivations_are_always_selected(text):
    selected = keys(text)

    assert {"TYPOLOGY", "ORTHOGRAPHY"} <= selected
    assert {f"DER.{d.upper()}" for d in DERIVATIONS} <= selected
    assert "COLLISION.X" not in selected


def test_articles_select_no_rule():
    assert keys("the dogs") == keys("dogs")


def test_only_the_needed_tense_and_person():
    selected = keys("I ate.")

    assert not {"VERB.PRESENT.1SG", "VERB.PAST.3SG", "VERB.FUTURE", "NOUN.PLURAL"} & selected


def test_you_gets_both_second_person_rules_without_the_llm():
    assert {"VERB.PRESENT.2SG", "VERB.PRESENT.2PL"} <= keys("You sing.")


def test_unambiguous_same_form_verb_does_not_call_the_llm():
    # 3sg: "she read" can only be past ("she reads" is the present).
    assert "VERB.PAST.3SG" in keys("She read the letter.")


def test_llm_fallback_fires_on_an_ambiguous_verb_and_drops_unknown_tags():
    llm = FakeLLM('{"concepts": [["verb", "past", "1sg"], ["verb", "made_up_tag"], ["bogus"]]}')

    concepts = grammar_concepts.identify_concepts("I read books.", "yopowi", llm=llm)

    assert len(llm.calls) == 1
    assert ["verb", "past", "1sg"] in concepts
    # A set with an unknown tag is dropped whole (["verb"] alone would match every verb rule).
    assert not any("bogus" in tags or "made_up_tag" in tags or tags == ["verb"] for tags in concepts)
    assert ["verb", "present", "1sg"] not in concepts


def test_llm_failure_falls_back_to_both_tenses():
    selected = keys("I read books.", llm=FakeLLM(error=LLMError("down")))

    assert {"VERB.PAST.1SG", "VERB.PRESENT.1SG"} <= selected


def test_unparseable_llm_reply_falls_back_to_both_tenses():
    selected = keys("I read books.", llm=FakeLLM("not json"))

    assert {"VERB.PAST.1SG", "VERB.PRESENT.1SG"} <= selected
