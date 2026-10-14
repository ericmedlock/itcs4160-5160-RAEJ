"""Phase 3/4: English parser, retrieval, translator, foreign (Yopowi) parser and router."""

import json

import pytest

from app.controller import english_parser, foreign_parser
from app.controller.retrieval import format_entry, retrieve
from app.controller.router import TranslationEngine
from app.controller.translator import TranslationFormatError, build_messages, parse_response, translate
from app.llm.base import LLMUnavailableError
from app.services.vector_service import VectorHit
from tests.fakes import FakeLLM

TYPOLOGY = ["typology", "word_order"]
ORTHOGRAPHY = ["orthography", "spelling"]


def groups(text):
    return english_parser.parse(text).tag_groups


# ----------------------------------------------------------------- unit: English tag mapping


@pytest.mark.unit
@pytest.mark.parametrize(
    "sentence, expected, absent",
    [
        ("I eat apples.", [["verb", "present", "1sg", "agreement"], ["noun", "plural"], ["pronoun"]], []),
        ("She ate the bread.", [["verb", "past", "3sg", "agreement"], ["pronoun"]], [["noun", "plural"]]),
        ("We will go.", [["verb", "future"], ["verb", "present", "1pl", "agreement"]], []),
        ("They are running.", [["verb", "progressive"], ["verb", "present", "3pl", "agreement"]], []),
        ("He has eaten.", [["verb", "perfect"], ["verb", "present", "3sg", "agreement"]], []),
        ("The house was built.", [["verb", "passive"], ["verb", "past", "3sg", "agreement"]], []),
        ("Do you see the dog?", [["verb", "question"], ["verb", "present", "2sg", "agreement"]], []),
        ("Eat the fish!", [["verb", "imperative"]], [["verb", "present", "2sg", "agreement"]]),
        ("The dogs run.", [["noun", "plural"], ["verb", "present", "3pl", "agreement"]], []),
        ("My friend's house is big.", [["noun", "possessive"], ["possessive", "determiner"], ["verb", "present", "3sg", "agreement"]], []),
        ("This tree is bigger.", [["adj", "comparative"]], []),
        ("She is the tallest.", [["adj", "superlative"]], []),
        ("You walked.", [["verb", "past", "2sg", "agreement"]], []),
        ("The child sleeps.", [["verb", "present", "3sg", "agreement"]], [["pronoun"]]),
        ("John and Mary walk.", [["verb", "present", "3pl", "agreement"]], []),
    ],
)
def test_english_tag_mapping(sentence, expected, absent):
    found = groups(sentence)
    for group in expected + [TYPOLOGY, ORTHOGRAPHY]:
        assert group in found, f"{group} missing for {sentence!r}: {found}"
    for group in absent:
        assert group not in found, f"{group} unexpected for {sentence!r}"


@pytest.mark.unit
def test_lookup_items_skip_articles_auxiliaries_and_punctuation():
    parse = english_parser.parse("The dogs will eat the apples.")
    assert [item.lemma for item in parse.items] == ["dog", "eat", "apple"]


@pytest.mark.unit
def test_lookup_items_keep_copula_pronouns_and_prepositions():
    assert [i.lemma for i in english_parser.parse("I am in the house.").items] == ["i", "be", "in", "house"]


@pytest.mark.unit
def test_multiword_gloss_is_one_item():
    parse = english_parser.parse("I wake up.", known_glosses={"wake up", "wake"})
    assert [i.lemma for i in parse.items] == ["i", "wake up"]


@pytest.mark.unit
def test_surface_word_used_when_spacy_lemma_is_not_a_gloss():
    """Gate 3: spaCy lemmatizes 'specimen' as 'speciman' (like women -> woman), so the dictionary gloss was missed."""
    parse = english_parser.parse("specimen", known_glosses={"specimen"})
    assert [i.lemma for i in parse.items] == ["specimen"]
    # A known lemma still wins over the surface form, and nothing changes without a dictionary.
    assert [i.lemma for i in english_parser.parse("apples", known_glosses={"apple", "apples"}).items] == ["apple"]
    assert [i.lemma for i in english_parser.parse("specimen").items] == ["speciman"]


# ----------------------------------------------------------------- unit: retrieval


class FakeVector:
    def __init__(self, hits):
        self.hits, self.queries = hits, []

    def search(self, text, top=5):
        self.queries.append(text)
        return self.hits.get(text, [])


@pytest.mark.unit
def test_exact_match_ranks_specific_word_first_and_trims_hubs(registry):
    result = retrieve(english_parser.parse("I eat.").items, registry)
    eat = next(e for e in result.entries if e.lemma == "eat")
    assert eat.match == "exact"
    assert [c.spelling for c in eat.candidates] == ["khipkhe", "kult"]
    kult = eat.candidates[1]
    assert kult.gloss == "eat" and len(kult.also) == 3 and kult.more == 25
    line = format_entry(eat)
    assert line.startswith("- eat: khipkhe [verb] 'eat'")
    assert "+25 more" in line
    assert result.oov == []


def _hit(registry, spelling, similarity):
    [lexeme] = registry.lexicon.by_spelling[spelling]
    sense = lexeme.senses[0]
    return VectorHit(lexeme_id=lexeme.lexeme_id, spelling=spelling, pos_code=lexeme.pos_code, sense_count=lexeme.sense_count,
                     sense_id=sense.sense_id, gloss=sense.gloss, similarity=similarity)


@pytest.mark.unit
def test_vector_fallback_above_threshold(registry):
    hit = _hit(registry, "khipkhe", 0.81)
    vector = FakeVector({"verb: devour": [hit]})
    result = retrieve(english_parser.parse("I devour.").items, registry, vector=vector, threshold=0.7)
    devour = next(e for e in result.entries if e.lemma == "devour")
    assert devour.match == "vector"
    assert devour.candidates[0].spelling == "khipkhe" and devour.candidates[0].similarity == 0.81
    assert vector.queries == ["verb: devour"]


@pytest.mark.unit
def test_oov_when_nothing_matches(registry):
    low = _hit(registry, "khipkhe", 0.40)
    result = retrieve(english_parser.parse("I devour.").items, registry, vector=FakeVector({"verb: devour": [low]}), threshold=0.7)
    assert [o.lemma for o in result.oov] == ["devour"]
    assert result.oov[0].reason == "no dictionary match; best vector match 0.40 is below 0.70"
    assert [e.lemma for e in result.entries] == ["i"]


@pytest.mark.unit
def test_names_are_oov_without_vector_search(registry):
    vector = FakeVector({})
    result = retrieve(english_parser.parse("John walks.").items, registry, vector=vector, threshold=0.7)
    assert [(o.term, o.reason) for o in result.oov] == [("John", "name: keep as written")]
    assert vector.queries == []


# ----------------------------------------------------------------- unit: translator


def _messages(registry, grammar, text="I eat apples."):
    parse = english_parser.parse(text, known_glosses=registry.lexicon.by_gloss)
    retrieval = retrieve(parse.items, registry)
    return build_messages(
        direction="en_to_target", source_text=text, lang_name=registry.name,
        grammar_text=grammar.render_prompt(parse.tag_groups),
        entries=retrieval.entries, oov=retrieval.oov,
    )


@pytest.mark.unit
def test_prompt_contains_entries_rules_and_json_contract(registry, grammar):
    system, human = _messages(registry, grammar)
    assert system.type == "system" and human.type == "human"
    assert "Yopowi" in system.content
    assert "VERB.PRESENT.1SG" in system.content and "NOUN.PLURAL" in system.content and "TYPOLOGY" in system.content
    assert "VERB.PAST.1SG" not in system.content
    assert '{"translation"' in system.content
    assert "khipkhe" in human.content and "nong" in human.content and "kid" in human.content
    assert "I eat apples." in human.content


@pytest.mark.unit
def test_prompt_lists_oov_words(registry):
    from app.controller.fallback import handle_no_match

    _, human = build_messages("en_to_target", "I devour.", "Yopowi", "", [], [handle_no_match("devour", "devour", "no match")])
    assert "devour" in human.content and "Unknown" in human.content


@pytest.mark.unit
@pytest.mark.parametrize(
    "raw",
    [
        '{"translation": "kid khipkhe", "notes": "n"}',
        '```json\n{"translation": "kid khipkhe", "notes": "n"}\n```',
        'Here you go: {"translation": "kid khipkhe", "notes": "n"} done',
        '<think>hmm</think>{"translation": "kid khipkhe"}',
    ],
)
def test_parse_response_is_defensive(raw):
    assert parse_response(raw)["translation"] == "kid khipkhe"


@pytest.mark.unit
@pytest.mark.parametrize("raw", ["kid khipkhe", '{"notes": "no translation key"}', '{"translation": 5}', "{broken"])
def test_parse_response_rejects_bad_output(raw):
    with pytest.raises(ValueError):
        parse_response(raw)


@pytest.mark.unit
def test_translate_repairs_once(registry, grammar):
    llm = FakeLLM(["sure! kid khipkhe", '{"translation": "kid khipkhe nong", "notes": "fixed"}'])
    result = translate(llm, _messages(registry, grammar))
    assert result.translation == "kid khipkhe nong" and result.attempts == 2
    assert "valid JSON" in llm.prompts[1][-1].content


@pytest.mark.unit
def test_translate_gives_up_after_repair(registry, grammar):
    with pytest.raises(TranslationFormatError):
        translate(FakeLLM(["nope", "still nope"]), _messages(registry, grammar))


@pytest.mark.unit
def test_translate_propagates_llm_down(registry, grammar):
    with pytest.raises(LLMUnavailableError):
        translate(FakeLLM(error=LLMUnavailableError("LM Studio is not reachable")), _messages(registry, grammar))


# ----------------------------------------------------------------- unit: foreign (Yopowi -> English) parser


def kinds(token_analysis):
    return {(a.kind, a.spelling, tuple(a.affixes)) for a in token_analysis.analyses}


@pytest.mark.unit
def test_tokenizer_prefers_longest_multiword_entry(registry):
    assert foreign_parser.tokenize("Ye nal kult.", registry) == ["ye nal", "kult"]


@pytest.mark.unit
def test_exact_word(registry, grammar):
    [token] = foreign_parser.parse("khipkhe", registry, grammar).tokens
    assert ("word", "khipkhe", ()) in kinds(token)
    assert token.analyses[0].gloss == "eat"


@pytest.mark.unit
def test_prefix_analysis_uses_spelled_affix_and_condition(registry, grammar):
    # kult starts with a consonant -> VERB.PAST.1SG 'else' allomorph ⁿdi- (spelled ndi-)
    [token] = foreign_parser.parse("ndikult", registry, grammar).tokens
    assert ("affixed", "kult", ("VERB.PAST.1SG",)) in kinds(token)
    # ab starts with a vowel -> the '#V' allomorph ⁿd- (spelled nd-)
    [token] = foreign_parser.parse("ndab", registry, grammar).tokens
    assert ("affixed", "ab", ("VERB.PAST.1SG",)) in kinds(token)
    # the wrong allomorph for the stem is rejected
    [token] = foreign_parser.parse("ndkult", registry, grammar).tokens
    assert ("affixed", "kult", ("VERB.PAST.1SG",)) not in kinds(token)


@pytest.mark.unit
def test_no_stacked_agreement_and_affix_pos_must_match_stem(registry, grammar):
    [token] = foreign_parser.parse("ndikult", registry, grammar).tokens
    assert all(sum(1 for k in a.affixes if k.count(".") == 2 and k.split(".")[1] in ("PRESENT", "PAST")) <= 1 for a in token.analyses)
    [token] = foreign_parser.parse("nong", registry, grammar).tokens
    assert ("word", "nong", ()) in kinds(token)
    assert not any("ADJ.SUPERLATIVE" in a.affixes for a in token.analyses)  # ong is a noun


@pytest.mark.unit
def test_suffix_analysis(registry, grammar):
    # khipkhe ends in a vowel -> DER.ADVERB 'V#' allomorph -sk
    [token] = foreign_parser.parse("khipkhesk", registry, grammar).tokens
    assert ("affixed", "khipkhe", ("DER.ADVERB",)) in kinds(token)


@pytest.mark.unit
def test_hyphenated_affix_is_joined(registry, grammar):
    # gpt-oss sometimes writes "cha-khipkhe"; dictionary spellings never contain hyphens.
    [token] = foreign_parser.parse("cha-khipkhe", registry, grammar).tokens
    assert token.token == "chakhipkhe"
    assert ("affixed", "khipkhe", ("VERB.PRESENT.1SG",)) in kinds(token)


@pytest.mark.unit
def test_collision_is_flagged_not_guessed(registry, grammar):
    [token] = foreign_parser.parse("mba", registry, grammar).tokens
    found = kinds(token)
    assert ("word", "mba", ()) in found
    assert any(kind == "particle" and affixes == ("VERB.FUTURE",) for kind, _, affixes in found)
    assert token.ambiguous and token.collision_rules == ["COLLISION.ᵐba"]


@pytest.mark.unit
def test_unknown_word(registry, grammar):
    parse = foreign_parser.parse("zzqx khipkhe", registry, grammar)
    assert parse.tokens[0].analyses == []
    assert parse.unknown == ["zzqx"]
    assert parse.validity == 0.5


# ----------------------------------------------------------------- unit: router with the fake LLM


@pytest.mark.unit
def test_router_round_trip(registry, grammar_source):
    llm = FakeLLM([
        json.dumps({"translation": "kid khipkhe nong", "notes": "forward"}),
        json.dumps({"translation": "I eat apples.", "notes": "back"}),
    ])
    engine = TranslationEngine(registry, llm, grammar=grammar_source)
    outcome = engine.translate("I eat apples.", source_lang="en", target_lang="yopowi", round_trip=True)
    assert outcome.direction == "en_to_target"
    assert outcome.translation == "kid khipkhe nong"
    assert outcome.back_translation == "I eat apples."
    assert "VERB.PRESENT.1SG" in outcome.rules_used
    assert {t.token for t in outcome.analyses.tokens} == {"kid", "khipkhe", "nong"}
    assert set(outcome.timings) >= {"parse_ms", "retrieve_ms", "llm_ms", "back_ms", "total_ms"}
    assert "Yopowi" in llm.prompts[1][0].content and "kid khipkhe nong" in llm.prompts[1][1].content


@pytest.mark.unit
def test_router_target_to_english(registry, grammar_source):
    llm = FakeLLM([json.dumps({"translation": "I ate.", "notes": ""})])
    outcome = TranslationEngine(registry, llm, grammar=grammar_source).translate("kid ndikult", source_lang="yopowi", target_lang="en")
    assert outcome.direction == "target_to_en" and outcome.translation == "I ate."
    assert "VERB.PAST.1SG" in outcome.rules_used


@pytest.mark.unit
def test_router_retrieval_off_sends_no_dictionary(registry, grammar_source):
    llm = FakeLLM([json.dumps({"translation": "x", "notes": ""})])
    outcome = TranslationEngine(registry, llm, grammar=grammar_source).translate("I eat apples.", "en", "yopowi", retrieval=False)
    assert outcome.entries == [] and "khipkhe" not in llm.prompts[0][1].content
    assert "VERB.PRESENT.1SG" in llm.prompts[0][0].content


@pytest.mark.unit
def test_router_rejects_unsupported_pair(registry, grammar_source):
    with pytest.raises(ValueError, match="klingon"):
        TranslationEngine(registry, FakeLLM(), grammar=grammar_source).translate("x", "en", "klingon")


# ----------------------------------------------------------------- live: real LM Studio


LIVE_SENTENCES = ["I eat apples.", "The dog sleeps in the house.", "We will walk to the river.", "She ate the bread.", "Do you see the big tree?"]


@pytest.mark.live
def test_live_translate_five_sentences(registry, grammar_source):
    from app.llm.client import get_llm_client

    engine = TranslationEngine(registry, get_llm_client(), grammar=grammar_source)
    scores = []
    for sentence in LIVE_SENTENCES:
        outcome = engine.translate(sentence, "en", "yopowi")
        assert outcome.translation.strip(), sentence
        scores.append(outcome.analyses.validity)
        print(f"live: {sentence!r} -> {outcome.translation!r} validity={outcome.analyses.validity:.2f} unknown={outcome.analyses.unknown} llm_ms={outcome.timings['llm_ms']}")
    mean = sum(scores) / len(scores)
    print(f"live: mean validity {mean:.2f}")
    assert mean >= 0.8
