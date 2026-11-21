"""Tests for app.prompting.render: the renderers shared by full-context and RAG mode."""

import json
from pathlib import Path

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


# ---------------------------------------------------------------- readable text (SCRUM-129)
FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "yopowi_grammar_rules.json").read_text(encoding="utf-8"))
REAL = {r["rule_key"]: _rule(r["rule_key"], r["kind"], r["doc"]) for r in FIXTURE["rules"]}
RAG_RULES = [rule for rule in REAL.values() if rule.kind != "collision"]


def _text(rule_key) -> str:
    return render.render_rule_text(REAL[rule_key], YOPOWI_SPELLING)


@pytest.mark.parametrize("rule_key, line", [
    # The three examples in SCRUM-129:
    ("VERB.PRESENT.1SG", "VERB.PRESENT.1SG: verb, present tense, 1SG (I): prefix cha- /ʧa-/"),
    ("NOUN.PLURAL", "NOUN.PLURAL: noun plural: prefix otn- /otn-/ if the stem starts with a vowel; "
                    "otherwise otna- /otna-/"),
    ("VERB.FUTURE", "VERB.FUTURE: future: word mba /ᵐba/ before the verb"),
    # One per remaining shape in the RAG set:
    ("VERB.PRESENT.2SG", "VERB.PRESENT.2SG: verb, present tense, 2SG (you, one person): prefix ts- /ʦ-/ "
                         "if the stem starts with a vowel; otherwise tse- /ʦe-/"),
    ("ADJ.COMPARATIVE", "ADJ.COMPARATIVE: adjective comparative: prefix h- /h-/ if the stem starts with a vowel; "
                        "otherwise hi- /hi-/"),
    ("DER.ADVERB", "DER.ADVERB: derivation, adverb: suffix -sk /-sk/ if the stem ends with a vowel; "
                   "otherwise -isk /-isk/"),
    ("DER.DIM", "DER.DIM: derivation, diminutive: prefix no- /no-/"),
    ("VERB.PROGRESSIVE", "VERB.PROGRESSIVE: progressive: word mbils /ᵐbils/ before the verb"),
    ("PRON.SET", "PRON.SET: subject pronouns: I = kid /kid/, you = lus /lus/, he = wu /wu/, she = kankh /kanx/, "
                 "we = ni /ni/, you all = tsi /ʦi/, they = ho /ho/. Object pronouns: me = ndik /ⁿdik/, "
                 "you = wamb /waᵐb/, him = ka /ka/, her = higch /higʧ/, us = yi /ji/, you all = eng /eᵑg/, "
                 "them = i /i/."),
    ("POSS.DET.SET", "POSS.DET.SET: possessive words: my = kigch /kigʧ/, your = o /o/, his = ndi /ⁿdi/, "
                     "her = ka /ka/, our = lo /lo/, your (you all) = khug /xug/, their = no /no/."),
    ("ORTHOGRAPHY", "ORTHOGRAPHY: forms are shown as spelling /IPA/; spelling replaces, in order: "
                    "j→y, ⁿd→nd, ᵑg→ng, ᵐb→mb, ʧ→ch, ʦ→ts, x→kh."),
    ("COLLISION.e", "COLLISION.e: e /e/ is both the affix VERB.IMPERATIVE and the word e 'something'."),
])
def test_render_rule_text_exact_lines(rule_key, line) -> None:
    assert _text(rule_key) == line


def test_typology_text_keeps_definitions_and_drops_lead_ins_and_headings() -> None:
    lines = _text("TYPOLOGY").splitlines()

    assert lines[0] == ("TYPOLOGY: word order subject–verb–indirect object–object (S-V-IO-O); adjectives go "
                        "after the noun; postpositions: each adposition goes right after the noun phrase it governs, never "
                        "before it; no articles (no 'the' or 'a'); number base 10.")
    assert lines[1] == ("TYPOLOGY note (Verbs): The progressive aspect refers to actions that are happening "
                        "at the time of speaking, such as ‘I am learning’.")
    assert len(lines) == 7 and all(line.startswith("TYPOLOGY") for line in lines)
    assert not any(line.endswith(":") for line in lines)
    assert "standalone particle word" not in _text("TYPOLOGY")  # a lead-in; VERB.FUTURE covers it
    assert "Perfect aspect" not in _text("TYPOLOGY")  # a heading


def test_every_rag_rule_renders_as_text_with_its_key_and_no_json() -> None:
    assert len(RAG_RULES) == 40
    text = render.render_grammar(RAG_RULES, fmt="text")
    keys = {rule.rule_key for rule in RAG_RULES}

    assert len(text.splitlines()) == 40 + 6  # 6 TYPOLOGY notes
    for line in text.splitlines():
        assert line.split(":")[0].split(" note ")[0] in keys
    for rule in RAG_RULES:
        if rule.kind in ("affix", "particle"):
            assert "{" not in render.render_rule_text(rule, YOPOWI_SPELLING)


def test_render_grammar_text_without_a_table_shows_ipa_as_spelling() -> None:
    assert render.render_grammar([REAL["VERB.FUTURE"]], fmt="text") == \
        "VERB.FUTURE: future: word ᵐba /ᵐba/ before the verb"


def test_render_grammar_rejects_an_unknown_format() -> None:
    with pytest.raises(ValueError, match="PROMPT_GRAMMAR_FORMAT"):
        render.render_grammar(RAG_RULES, fmt="yaml")


@pytest.mark.parametrize("doc, line", [
    ({"rule": "The possessive word goes after the noun.", "examples": [{"en": "my mother", "yo": "al kigch"}],
      "rationale": "matches adjectives", "decided_by": "Alec", "source": "team"},
     "CONV.X: The possessive word goes after the noun. Examples: my mother → al kigch."),
    ({"text": "Undecided", "examples": ["gs-068"]}, "CONV.X: Undecided. Examples: gs-068."),
    ({"description": "No examples"}, "CONV.X: No examples."),
])
def test_convention_rules_render_as_text_plus_examples(doc, line) -> None:
    assert render.render_rule_text(_rule("CONV.X", "convention", doc), YOPOWI_SPELLING) == line


def test_unknown_kind_falls_back_to_compact_json() -> None:
    rule = _rule("NEW.KIND", "something_new", {"a": [1, "ᵐb"]})

    assert render.render_rule_text(rule, YOPOWI_SPELLING) == 'NEW.KIND [something_new]: {"a":[1,"ᵐb"]}'


def test_adpositions_shown_as_postpositions_only_when_the_typology_says_so() -> None:
    class Row:
        spelling, pos_code, raw_english = "chu", "prep", "at"

    post = _rule("TYPOLOGY", "typology", {"adposition": "postposition"})
    pre = _rule("TYPOLOGY", "typology", {"adposition": "preposition"})

    assert render.pos_names([post]) == {"prep": "postposition"}
    assert render.pos_names([pre]) == {} and render.pos_names([]) == {}
    assert render.render_context([post], [Row()]).endswith("chu,postposition,at")
    assert render.render_context([pre], [Row()]).endswith("chu,prep,at")
