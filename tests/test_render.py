"""Tests for app.prompting.render: the renderers shared by full-context and RAG mode."""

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
