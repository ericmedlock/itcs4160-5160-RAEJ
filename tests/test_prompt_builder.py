"""Tests for app.prompting.builder (no DB, no LLM: the services are monkeypatched)."""

import json
from pathlib import Path

import pytest

from app.models.schemas import GrammarRule, Lexeme
from app.prompting import builder, render

GOLD_SET = Path(__file__).resolve().parents[1] / "data" / "gold_set.json"
SENTENCE = "My mother will buy a blue umbrella."


def _rule(rule_key, kind, doc):
    return GrammarRule(rule_key=rule_key, kind=kind, concept_tags=[], doc=doc, source_hash="h")


def _lexeme(spelling, pos_code, raw_english):
    return Lexeme(spelling=spelling, ipa="x", pos_code=pos_code, raw_english=raw_english,
                  sense_count=1, source_row_hash="h")


RULES = [
    _rule("WORD_ORDER", "typology", {"order": "SOV", "nested": {"a": {}}}),
    _rule("FUTURE.PARTICLE", "particle", {"form": "mba", "note": "{not a variable}"}),
]
ORTHOGRAPHY = _rule("ORTHOGRAPHY", "orthography", {"ipa_to_spelling": [["ᵐb", "mb"], ["ʧ", "ch"]]})
FUTURE = _rule("VERB.FUTURE", "particle", {"allomorphs": [{"ipa": "ᵐba", "position": "before_verb"}]})
LEXEMES = [
    _lexeme("akhu", "n", "umbrella"),
    _lexeme("al", "n", "mother"),
    _lexeme("gelub", "v", "buy; purchase"),
    _lexeme("yald", "n", "water"),
]


@pytest.fixture(autouse=True)
def fake_services(monkeypatch):
    monkeypatch.setattr(builder.dictionary_service, "get_lang_name", lambda lang: "Yopowi")
    monkeypatch.setattr(render.grammar_service, "get_all_rules", lambda lang: RULES)
    monkeypatch.setattr(render.dictionary_service, "get_all_lexemes", lambda lang: LEXEMES)
    monkeypatch.setattr(builder.grammar_service, "get_rules_by_kind",
                        lambda kind, lang: [ORTHOGRAPHY] if kind == "orthography" else [])


def _build(mode, prompt_version="v1"):
    words = LEXEMES[:3] if mode == "rag" else None
    rules = RULES if mode == "rag" else None
    return builder.build_prompt(SENTENCE, "en_to_target", mode, "yopowi",
                                words=words, rules=rules, prompt_version=prompt_version)


def _dictionary_lines(bundle):
    user = bundle.messages[1].content
    return user.split("## Dictionary\n", 1)[1].split("\n## ", 1)[0].splitlines()


@pytest.mark.parametrize("mode", ["full", "rag"])
def test_both_modes_render_context_first_and_sentence_last(mode) -> None:
    bundle = _build(mode)
    system, user = (m.content for m in bundle.messages)

    assert [m.type for m in bundle.messages] == ["system", "human"]
    assert system.startswith("You translate between English and Yopowi, a constructed language.")
    assert user.startswith("## Grammar\n")
    assert user.endswith(f"## Translate (en_to_target)\n{SENTENCE}")
    assert bundle.prompt_version == "v1"
    assert bundle.token_estimate > 0
    assert len(bundle.template_hash) == 64


def test_identical_instructions_in_both_modes() -> None:
    assert _build("full").messages[0].content == _build("rag").messages[0].content


def test_system_message_asks_for_spelling_not_ipa() -> None:
    assert "Write Yopowi in spelling, never IPA." in _build("rag").messages[0].content


def test_rag_fetches_the_spelling_table_when_orthography_is_not_given(monkeypatch) -> None:
    monkeypatch.setenv("PROMPT_GRAMMAR_FORMAT", "json")
    bundle = builder.build_prompt(SENTENCE, "en_to_target", "rag", "yopowi", words=[], rules=[FUTURE])

    assert '"ipa":"ᵐba","spelling":"mba"' in bundle.messages[1].content


def test_rag_uses_the_given_orthography_rule_without_fetching(monkeypatch) -> None:
    monkeypatch.setenv("PROMPT_GRAMMAR_FORMAT", "json")

    def no_fetch(kind, lang):
        raise AssertionError("should not fetch")

    monkeypatch.setattr(builder.grammar_service, "get_rules_by_kind", no_fetch)
    bundle = builder.build_prompt(SENTENCE, "en_to_target", "rag", "yopowi", words=[],
                                  rules=[FUTURE, ORTHOGRAPHY])

    assert '"spelling":"mba"' in bundle.messages[1].content


def test_system_message_shows_the_literal_json_reply_format() -> None:
    assert _build("rag").messages[0].content.endswith(
        'Reply with JSON only: {"translation": "...", "unknown_words": [...], "notes": "..."}'
    )


def test_rag_prompt_contains_only_the_given_words() -> None:
    assert _dictionary_lines(_build("rag")) == render.render_lexicon(LEXEMES[:3]).splitlines()
    assert "yald" not in _build("rag").messages[1].content


def test_full_prompt_contains_every_lexeme_line() -> None:
    assert _dictionary_lines(_build("full")) == render.render_lexicon(LEXEMES).splitlines()


def test_rule_doc_with_braces_renders_intact(monkeypatch) -> None:
    monkeypatch.setenv("PROMPT_GRAMMAR_FORMAT", "json")
    user = _build("rag").messages[1].content

    assert render.render_grammar(RULES) in user
    assert '"nested":{"a":{}}' in user and '"note":"{not a variable}"' in user


def test_v2_has_exactly_three_examples_and_no_test_sentences() -> None:
    user = _build("rag", "v2").messages[1].content
    examples = user.split("## Examples\n", 1)[1].split("\n## Translate", 1)[0]
    gold = json.loads(GOLD_SET.read_text(encoding="utf-8"))["sentences"]

    assert examples.count("English: ") == 3 and examples.count("Answer: ") == 3
    for sentence in gold:
        assert sentence["en"] not in user
        assert sentence["yo"] not in user


def test_v1_and_v2_share_identical_instructions_but_not_template_hash() -> None:
    v1, v2 = _build("full", "v1"), _build("full", "v2")

    assert v1.messages[0].content == v2.messages[0].content
    assert v1.template_hash != v2.template_hash
    assert v2.prompt_version == "v2"


def test_unknown_mode_or_version_raises() -> None:
    with pytest.raises(ValueError):
        _build("hybrid")
    with pytest.raises(ValueError):
        _build("rag", "v9")


# ---------------------------------------------------------------- grammar format (SCRUM-129)
def test_rag_renders_readable_text_by_default(monkeypatch) -> None:
    monkeypatch.delenv("PROMPT_GRAMMAR_FORMAT", raising=False)
    user = builder.build_prompt(SENTENCE, "en_to_target", "rag", "yopowi", words=[], rules=[FUTURE]).messages[1].content

    assert "VERB.FUTURE: word mba /ᵐba/ before the verb" in user  # FUTURE here has no category
    assert '"allomorphs"' not in user


def test_full_mode_uses_the_same_format(monkeypatch) -> None:
    monkeypatch.setenv("PROMPT_GRAMMAR_FORMAT", "text")
    user = _build("full").messages[1].content

    assert render.render_grammar(RULES, fmt="text") in user


def _legacy_hash(version) -> str:
    """template_hash as it was before SCRUM-129 (JSON grammar only)."""
    import hashlib
    text = builder.SYSTEM_TEMPLATE + "\n" + builder.USER_TEMPLATES[version]
    if version == "v2":
        text += "\n" + builder.render_examples()
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_template_hash_differs_by_format_and_json_is_unchanged(version) -> None:
    text, json_ = builder.template_hash(version, "text"), builder.template_hash(version, "json")

    assert text != json_
    assert json_ == _legacy_hash(version)


def test_bundle_hash_follows_prompt_grammar_format(monkeypatch) -> None:
    monkeypatch.setenv("PROMPT_GRAMMAR_FORMAT", "json")
    as_json = _build("rag").template_hash
    monkeypatch.setenv("PROMPT_GRAMMAR_FORMAT", "text")
    as_text = _build("rag").template_hash

    assert (as_json, as_text) == (builder.template_hash("v1", "json"), builder.template_hash("v1", "text"))


def test_unknown_grammar_format_is_an_error(monkeypatch) -> None:
    monkeypatch.setenv("PROMPT_GRAMMAR_FORMAT", "yaml")

    with pytest.raises(ValueError, match="PROMPT_GRAMMAR_FORMAT must be text or json"):
        _build("rag")


# --- SCRUM-130: target_to_en system template; forward hashes unchanged -------

# Recomputed for SCRUM-160 (shared full/RAG instructions); the SCRUM-130 values (v1 text 16e7a56a...)
# belong to the old instructions. en_to_target must keep these until the next deliberate template change.
FORWARD_HASHES = {
    ("v1", "text"): "b7d2f9e926ab9ab935f7f642f16005e9f363d9a9d73eb333b15a0c3207fec984",
    ("v1", "json"): "b8739663c10d55b51bb2b77742062516ff05eefae073fce103ee8332f4c1f241",
    ("v2", "text"): "9c2e8abefc263d4dd925bc295ef66f1f773bdacaa76ab07c960dcf88d8572e35",
    ("v2", "json"): "f9b061812c4323a7dcf038df2766b06892103ab9b44ef419e90e07d6c0303944",
}


@pytest.mark.parametrize("version, fmt", FORWARD_HASHES)
def test_forward_template_hashes_are_unchanged(version, fmt) -> None:
    assert builder.template_hash(version, fmt) == FORWARD_HASHES[(version, fmt)]
    assert builder.template_hash(version, fmt, "en_to_target") == FORWARD_HASHES[(version, fmt)]


def test_reverse_hash_differs_from_forward() -> None:
    assert builder.template_hash("v1", "text", "target_to_en") != FORWARD_HASHES[("v1", "text")]


def test_reverse_uses_the_reverse_system_template() -> None:
    bundle = builder.build_prompt("Kid mba chagakhku yald.", "target_to_en", "rag", "yopowi",
                                  words=LEXEMES, rules=RULES)
    system, user = (m.content for m in bundle.messages)

    assert system.startswith("You translate from Yopowi, a constructed language, into English.")
    assert "prefixes, suffixes or particles" in system and "[UNK:word]" in system
    assert '{"translation": "...", "unknown_words": [...], "notes": "..."}' in system
    assert "## Translate (target_to_en)" in user and user.endswith("Kid mba chagakhku yald.")
    assert bundle.template_hash == builder.template_hash("v1", direction="target_to_en")


def test_forward_still_uses_the_forward_system_template() -> None:
    system = _build("rag").messages[0].content

    assert system.startswith("You translate between English and Yopowi") and "into English" not in system


# --- SCRUM-127: the full-context baseline carries the team conventions ---------
CONVENTION = _rule("CONV.POSS.ORDER", "convention",
                   {"rule": "The possessive word goes after the noun it belongs to",
                    "examples": [{"en": "my dog", "yo": "nohisu kigch"}]})


@pytest.mark.parametrize("fmt", ["text", "json"])
def test_full_context_includes_the_team_convention_rules(monkeypatch, fmt) -> None:
    monkeypatch.setenv("PROMPT_GRAMMAR_FORMAT", fmt)
    monkeypatch.setattr(render.grammar_service, "get_all_rules", lambda lang: [*RULES, CONVENTION])
    grammar = _build("full").messages[1].content.split("## Dictionary\n", 1)[0]

    assert "CONV.POSS.ORDER" in grammar
    assert "The possessive word goes after the noun it belongs to" in grammar
