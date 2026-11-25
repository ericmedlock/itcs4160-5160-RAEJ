"""Output check for English -> target RAG translations (app.controller.output_check): offline."""

import pytest

from app.controller import output_check
from app.controller.output_check import tag_unknown_words
from app.models.schemas import GrammarRule, Lexeme, WordLookup


def _rule(key, kind, doc):
    return GrammarRule(rule_key=key, kind=kind, concept_tags=[], doc=doc, source_hash="h")


def _word(i, spelling, pos, gloss):
    return Lexeme(lexeme_id=i, spelling=spelling, ipa="x", pos_code=pos, raw_english=gloss, sense_count=1, source_row_hash="h")


RULES = [
    _rule("ORTHOGRAPHY", "orthography", {"ipa_to_spelling": [["ʧ", "ch"], ["ᵐb", "mb"]]}),
    _rule("VERB.FUTURE", "particle", {"allomorphs": [{"ipa": "ᵐba", "position": "before_verb"}]}),
    _rule("VERB.PRESENT.1SG", "affix", {"allomorphs": [{"ipa": "ʧa", "position": "prefix", "if": "#V"},
                                                       {"ipa": "ʧ", "position": "prefix", "else": True}]}),
    _rule("DER.DOER", "affix", {"allomorphs": [{"ipa": "ulʧ", "position": "suffix"}]}),
    _rule("PRON.SET", "pronoun_set", {"1SG": {"nom": "kid", "acc": "ⁿdik"}}),
    _rule("TYPOLOGY", "typology", {"word_order": "S-V-O", "notes": {"x": ["dogʼs bone."]}}),
]
WORDS = [_word(1, "lub", "v", "buy"), _word(2, "al", "n", "mother"), _word(3, "tsewch tsunw", "n", "morning"),
         _word(4, "kuchu", "adj", "bad")]


def _lookup(word, pos, ids):
    return WordLookup(word=word, lemma=word, pos=pos, handling="exact match", lexeme_ids=ids)


LOOKUPS = [_lookup("mother", "NOUN", [2]), _lookup("buy", "VERB", [1]), _lookup("morning", "NOUN", [3])]


def _check(text, lookups=LOOKUPS, words=WORDS):
    return output_check.check_output(text, words, RULES, lookups)


def test_retrieved_words_grammar_forms_and_affixed_words_are_verified():
    result = _check("Kid mba cha-lub al, tsewch tsunw.")  # pronoun set, particle, prefix + stem, words

    assert result.unverified_words == [] and result.missing_words == []


def test_affixes_stack_and_suffixes_work():
    assert _check("chachlub al tsewch tsunw").unverified_words == []  # cha + ch + lub (two prefixes)
    assert _check("lubulch al tsewch tsunw").unverified_words == []  # lub + -ulch


def test_a_word_that_is_neither_retrieved_nor_in_the_grammar_is_unverified():
    result = _check("kid mba dogʼs lub al tsewch tsunw")

    assert result.unverified_words == ["dogʼs"]


def test_unk_tags_numbers_and_punctuation_are_ignored():
    result = _check("al [UNK:blue] lub 25 (tsewch tsunw)!")

    assert result.unverified_words == []


def test_example_words_in_typology_notes_do_not_count_as_allowed():
    assert _check("bone al lub tsewch tsunw").unverified_words == ["bone"]


def test_a_matched_content_word_with_no_candidate_in_the_output_is_missing():
    result = _check("al tsewch tsunw")  # no "lub"

    assert result.missing_words == ["buy"] and result.unverified_words == []


def test_a_multiword_candidate_needs_all_its_parts_and_affixed_forms_count():
    assert _check("al lub tsewch").missing_words == ["morning"]
    assert _check("al chlub tsewch tsunw").missing_words == []  # ch-lub counts as lub


def test_only_content_words_with_a_match_are_expected():
    lookups = [*LOOKUPS, WordLookup(word="my", lemma="my", pos="PRON", handling="exact match", lexeme_ids=[4]),
               WordLookup(word="blue", lemma="blue", pos="ADJ", handling="no match")]

    assert _check("al lub tsewch tsunw", lookups).missing_words == []


def test_hyphens_next_to_known_affixes_or_inside_retrieved_words_are_removed():
    from app.controller.output_check import join_affix_hyphens

    rules = [GrammarRule(rule_key="A", kind="affix", concept_tags=[], source_hash="h",
                         doc={"allomorphs": [{"ipa": "tse", "position": "prefix"}]}),
             GrammarRule(rule_key="B", kind="affix", concept_tags=[], source_hash="h",
                         doc={"allomorphs": [{"ipa": "ots", "position": "suffix"}]})]
    words = [Lexeme(spelling="gelub", ipa="x", pos_code="v", raw_english="buy", sense_count=1, source_row_hash="h")]

    assert join_affix_hyphens("lus tse-khend-ots.", rules, words) == "lus tsekhendots."
    assert join_affix_hyphens("Ge-lub akhu", rules, words) == "Gelub akhu"  # splits a retrieved word
    assert join_affix_hyphens("ab-cd x-y", rules, words) == "ab-cd x-y"  # no affix: left alone


@pytest.mark.parametrize("text, unknown, expected", [
    ("kid khipkhe", ["pizza"], "kid khipkhe [UNK:pizza]"),                     # dropped, no punctuation
    ("Kid khipkhe!", ["pizza"], "Kid khipkhe [UNK:pizza]!"),                    # dropped, before the final mark
    ("kid khipkhe pizza.", ["pizza"], "kid khipkhe [UNK:pizza]."),              # left in English: wrapped
    ("kid khipkhe Pizza.", ["pizza"], "kid khipkhe [UNK:pizza]."),              # any case
    ("kid khipkhe [unk:Pizza].", ["pizza"], "kid khipkhe [unk:Pizza]."),        # already tagged, any case
    ("kid pizzas.", ["pizza"], "kid pizzas [UNK:pizza]."),                      # only whole words are wrapped
    ("kid.", ["red", "pizza"], "kid [UNK:red] [UNK:pizza]."),                   # several, in order
    ("kid khipkhe.", [], "kid khipkhe."),                                       # nothing unknown
])
def test_tag_unknown_words(text, unknown, expected) -> None:
    assert tag_unknown_words(text, unknown) == expected
