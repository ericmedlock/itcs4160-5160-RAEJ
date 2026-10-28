"""Tests for app.prompting.render: the renderers shared by full-context and RAG mode."""

import pytest

from app.models.schemas import GrammarRule, Lexeme
from app.prompting import render


def _rule(rule_key, kind, doc):
    return GrammarRule(rule_key=rule_key, kind=kind, concept_tags=[], doc=doc, source_hash="h")


def _lexeme(spelling, pos_code, raw_english, ipa):
    return Lexeme(spelling=spelling, ipa=ipa, pos_code=pos_code, raw_english=raw_english,
                  sense_count=1, source_row_hash="h")


RULES = [
    _rule("VERB.PAST", "affix", {"gloss": "past", "allomorphs": [{"ipa": "əd", "env": "C#"}]}),
    _rule("WORD_ORDER", "typology", {"order": "SOV"}),
    _rule("PL", "affix", {"gloss": "plural"}),
]
LEXEMES = [
    _lexeme("abbig", "n", "button (pushbutton); knob", "abːig"),
    _lexeme("ach", "v", "vanish; disappear", "aʧ"),
]


def test_render_grammar_orders_by_kind_then_rule_key_with_compact_json() -> None:
    assert render.render_grammar(RULES) == (
        'PL [affix] {"gloss":"plural"}\n'
        'VERB.PAST [affix] {"gloss":"past","allomorphs":[{"ipa":"əd","env":"C#"}]}\n'
        'WORD_ORDER [typology] {"order":"SOV"}'
    )


YOPOWI_SPELLING = [["j", "y"], ["ⁿd", "nd"], ["ᵑg", "ng"], ["ᵐb", "mb"], ["ʧ", "ch"], ["ʦ", "ts"], ["x", "kh"]]
ORTHOGRAPHY = _rule("ORTHOGRAPHY", "orthography", {"ipa_to_spelling": YOPOWI_SPELLING})


@pytest.mark.parametrize("ipa, spelling", [
    ("jald", "yald"), ("ⁿdik", "ndik"), ("eᵑg", "eng"), ("waᵐb", "wamb"),
    ("kigʧ", "kigch"), ("ʦi", "tsi"), ("xug", "khug"),
    ("ᵐba", "mba"), ("ʧa", "cha"), ("ⁿda", "nda"), ("ni", "ni"),
])
def test_apply_orthography_each_mapping(ipa, spelling) -> None:
    assert render.apply_orthography(ipa, YOPOWI_SPELLING) == spelling


def test_apply_orthography_keeps_the_stored_order() -> None:
    assert render.apply_orthography("ab", [["a", "b"], ["b", "c"]]) == "cc"
    assert render.apply_orthography("ab", [["b", "c"], ["a", "b"]]) == "bc"


def test_render_grammar_adds_spelling_after_each_ipa() -> None:
    rules = [
        ORTHOGRAPHY,
        _rule("VERB.FUTURE", "particle", {"allomorphs": [{"ipa": "ᵐba", "position": "before_verb"}]}),
        _rule("VERB.PRESENT.2PL", "affix", {"allomorphs": [{"if": "#V", "ipa": "ʧ", "position": "prefix"},
                                                           {"ipa": "ʧe", "else": True, "position": "prefix"}]}),
        _rule("COLLISION.e", "collision", {"ipa": "e", "lexemes": ["e 'something'"]}),
    ]
    lines = render.render_grammar(rules).splitlines()

    assert lines[0] == 'VERB.PRESENT.2PL [affix] {"allomorphs":[{"if":"#V","ipa":"ʧ","spelling":"ch","position":"prefix"},' \
                       '{"ipa":"ʧe","spelling":"che","else":true,"position":"prefix"}]}'
    assert lines[1] == 'COLLISION.e [collision] {"ipa":"e","spelling":"e","lexemes":["e \'something\'"]}'
    assert lines[3] == 'VERB.FUTURE [particle] {"allomorphs":[{"ipa":"ᵐba","spelling":"mba","position":"before_verb"}]}'


def test_render_grammar_spells_pronoun_and_possessive_sets() -> None:
    rules = [
        ORTHOGRAPHY,
        _rule("PRON.SET", "pronoun_set", {"2PL": {"acc": "eᵑg", "nom": "ʦi"}}),
        _rule("POSS.DET.SET", "possessive_set", {"1SG": "kigʧ"}),
    ]
    text = render.render_grammar(rules)

    assert 'PRON.SET [pronoun_set] {"2PL":{"acc":{"ipa":"eᵑg","spelling":"eng"},"nom":{"ipa":"ʦi","spelling":"tsi"}}}' in text
    assert 'POSS.DET.SET [possessive_set] {"1SG":{"ipa":"kigʧ","spelling":"kigch"}}' in text


def test_render_grammar_uses_a_given_table_and_never_changes_the_rules() -> None:
    future = _rule("VERB.FUTURE", "particle", {"allomorphs": [{"ipa": "ᵐba"}]})
    before = future.model_dump()

    assert '"spelling":"mba"' in render.render_grammar([future], YOPOWI_SPELLING)
    assert future.model_dump() == before
    assert render.render_grammar([future]) == 'VERB.FUTURE [particle] {"allomorphs":[{"ipa":"ᵐba"}]}'


def test_render_lexicon_one_line_per_lexeme_without_ipa() -> None:
    text = render.render_lexicon(LEXEMES)

    assert text == "abbig,n,button (pushbutton); knob\nach,v,vanish; disappear"
    assert "abːig" not in text and "aʧ" not in text


def test_render_lexicon_accepts_any_object_with_the_three_attributes() -> None:
    class Row:
        spelling, pos_code, raw_english = "yald", "n", "water"

    assert render.render_lexicon([Row()]) == "yald,n,water"


def test_render_full_context_uses_all_rules_and_all_lexemes(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(render.grammar_service, "get_all_rules",
                        lambda lang: calls.append(("rules", lang)) or RULES)
    monkeypatch.setattr(render.dictionary_service, "get_all_lexemes",
                        lambda lang: calls.append(("lexemes", lang)) or LEXEMES)

    text = render.render_full_context("yopowi")

    assert calls == [("rules", "yopowi"), ("lexemes", "yopowi")]
    assert text == (
        "## Grammar\n" + render.render_grammar(RULES)
        + "\n## Dictionary\n" + render.render_lexicon(LEXEMES)
    )
