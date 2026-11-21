"""Tests for SCRUM-130/131: whole-word Yopowi parsing and reverse (target_to_en) retrieval with candidate stems."""

from contextlib import closing

import pytest

from app.controller import foreign_parser, router
from app.models.schemas import GrammarRule
from app.services import grammar_service
from db.init_db import connect


def test_parse_strips_punctuation_lowercases_and_keeps_the_original_text():
    segments = foreign_parser.parse('Al kigch, "mba" gelub?! khablodi chu.')

    assert [s.text for s in segments] == ["Al", "kigch,", '"mba"', "gelub?!", "khablodi", "chu."]
    assert [s.lemma for s in segments] == ["al", "kigch", "mba", "gelub", "khablodi", "chu"]
    assert all(s.part_of_speech is None for s in segments)


def test_parse_drops_punctuation_only_tokens_and_handles_empty_text():
    assert [s.lemma for s in foreign_parser.parse("Ni ko ? ;")] == ["ni", "ko"]
    assert foreign_parser.parse("   ") == []


# --- reverse retrieval against the dictionary (read-only) ---------------------

def _retrieve(text):
    with closing(connect()) as conn, conn:
        return router.retrieve_foreign(foreign_parser.parse(text), "yopowi", conn)


def _spellings(ids):
    with closing(connect()) as conn, conn.cursor() as cur:
        cur.execute("SELECT lexeme_id, spelling FROM lexeme WHERE lexeme_id = ANY(%s)", (ids,))
        found = dict(cur.fetchall())
    return [found[i] for i in ids]


@pytest.mark.integration
def test_reverse_retrieval_finds_a_whole_word():
    ids, oov = _retrieve("Yald.")

    assert _spellings(ids) == ["yald"] and oov == []


@pytest.mark.integration
def test_reverse_retrieval_prefers_a_two_word_spelling():
    ids, oov = _retrieve("Lilts mbamb yald.")

    # "lilts mbamb" (eyelid) is one lexeme; "lilts" (lid) and "mbamb" (eye) are not looked up alone.
    assert _spellings(ids) == ["lilts mbamb", "yald"] and oov == []


@pytest.mark.integration
def test_reverse_retrieval_lists_unknown_words():
    ids, oov = _retrieve("Gelub yald.")

    assert _spellings(ids) == ["yald"]
    assert [(w.term, w.source) for w in oov] == [("gelub", "spelling")]


@pytest.mark.integration
def test_reverse_retrieval_returns_every_homograph():
    ids, oov = _retrieve("ka")

    assert len(ids) == 3 and set(_spellings(ids)) == {"ka"} and oov == []


# --- SCRUM-131: candidate stems for words with no whole-spelling match --------

def _rule(rule_key, kind, doc):
    return GrammarRule(rule_key=rule_key, kind=kind, concept_tags=[], doc=doc, source_hash="h")


FAKE_RULES = [
    _rule("ORTHOGRAPHY", "orthography", {"ipa_to_spelling": [["ʧ", "ch"], ["ʦ", "ts"]]}),
    _rule("VERB.PRESENT.1SG", "affix", {"allomorphs": [{"ipa": "ʧa", "position": "prefix", "if": "#V"},
                                                       {"ipa": "ʧ", "position": "prefix", "else": True}]}),
    _rule("DER.X", "affix", {"allomorphs": [{"ipa": "oʦ", "position": "suffix"}]}),
    _rule("VERB.FUTURE", "particle", {"allomorphs": [{"ipa": "ᵐba", "position": "before_verb"}]}),
    _rule("COLLISION.X", "collision", {"ipa": "ʧa", "position": "prefix"}),  # not an affix rule
]


def test_affix_spellings_come_from_affix_rules_in_spelling_longest_first():
    prefixes, suffixes = router.affix_spellings(FAKE_RULES)

    assert prefixes == ["cha", "ch"]  # IPA -> spelling; conditions ignored; particles before_verb skipped
    assert suffixes == ["ots"]


def test_stem_candidates_hyphen_parts_then_one_prefix_one_suffix():
    prefixes, suffixes = router.affix_spellings(FAKE_RULES)

    # "cha" is a known prefix, so it isn't looked up as a word (follow-up on PR #26).
    assert router.hyphen_parts("cha-inbudn", prefixes, suffixes) == ["inbudn"]
    assert router.stem_candidates("cha-inbudn", prefixes, suffixes) == ["ainbudn", "inbudn"]
    assert router.stem_candidates("chatsiskots", prefixes, suffixes) == [  # longest first
        "atsiskots", "chatsisk", "tsiskots", "atsisk", "tsisk"]


def test_stem_candidates_reject_remainders_shorter_than_two_characters():
    prefixes, suffixes = router.affix_spellings(FAKE_RULES)

    assert router.stem_candidates("chau", prefixes, suffixes) == ["au"]  # "u" (cha-) is too short
    assert router.stem_candidates("chu", prefixes, suffixes) == []


def _retrieve_stems(text):
    rules = grammar_service.get_all_rules("yopowi")
    with closing(connect()) as conn, conn:
        return router.retrieve_foreign(foreign_parser.parse(text), "yopowi", conn, rules)


@pytest.mark.integration
def test_hyphen_split_finds_the_stem():
    ids, oov = _retrieve_stems("cha-inbudn")

    assert "inbudn" in _spellings(ids) and oov == []


@pytest.mark.integration
def test_prefix_strip_finds_the_stem():
    ids, oov = _retrieve_stems("gelub")  # ge- + lub "buy"

    assert _spellings(ids) == ["lub"] and oov == []


@pytest.mark.integration
def test_prefix_strip_on_an_unhyphenated_word():
    ids, oov = _retrieve_stems("chainbudn")  # cha- + inbudn "like"

    assert _spellings(ids) == ["inbudn"] and oov == []


@pytest.mark.integration
def test_suffix_strip_finds_the_stem():
    ids, oov = _retrieve_stems("yaldik")  # yald "water" + -ik

    assert _spellings(ids) == ["yald"] and oov == []


@pytest.mark.integration
def test_a_one_character_stem_is_not_accepted():
    # ge- + u: "u" is a dictionary word ("be"), but too short to accept as a stem.
    ids, oov = _retrieve_stems("geu")

    assert ids == [] and [w.term for w in oov] == ["geu"]


@pytest.mark.integration
def test_a_word_with_no_stem_match_is_still_unknown():
    ids, oov = _retrieve_stems("zzqx")

    assert ids == [] and [(w.term, w.source) for w in oov] == [("zzqx", "spelling")]


@pytest.mark.integration
def test_a_whole_spelling_match_is_not_affix_stripped():
    # tsisk "book"; its stripped forms isk, is, tsi and tsis are all words too.
    ids, oov = _retrieve_stems("tsisk")

    assert _spellings(ids) == ["tsisk"] and oov == []


def test_hyphenated_known_prefix_part_is_not_a_word_candidate():
    prefixes, suffixes = router.affix_spellings(FAKE_RULES)

    assert router.hyphen_parts("cha-inbudn", prefixes, suffixes) == ["inbudn"]


def test_hyphenated_first_part_that_is_not_a_prefix_is_kept():
    prefixes, suffixes = router.affix_spellings(FAKE_RULES)

    assert router.hyphen_parts("lilts-mbamb", prefixes, suffixes) == ["lilts", "mbamb"]


def test_hyphenated_known_suffix_part_is_dropped():
    prefixes, suffixes = router.affix_spellings(FAKE_RULES)

    assert router.hyphen_parts("tsisk-ots", prefixes, suffixes) == ["tsisk"]


def test_a_stem_that_is_itself_an_affix_is_rejected():
    prefixes, suffixes = router.affix_spellings(FAKE_RULES)  # prefixes cha, ch; suffix ots

    # "chots" minus ch- is "ots" (a suffix, rejected); "chcha" minus ch- is "cha" (a prefix, rejected).
    assert router.stem_candidates("chots", prefixes, suffixes) == []
    assert router.stem_candidates("chcha", prefixes, suffixes) == []
    assert router.stem_candidates("chtsi", prefixes, suffixes) == ["tsi"]


@pytest.mark.integration
def test_a_hyphenated_word_gets_one_analysis_not_every_substring():
    # no- is the DIM prefix: only "ndik" is looked up, not nondik's substrings (ndi, nond, ond).
    ids, oov = _retrieve_stems("no-ndik")

    assert set(_spellings(ids)) == {"ndik"} and oov == []


@pytest.mark.integration
def test_a_stem_that_is_a_known_affix_is_not_a_match():
    # yu- (prefix) + -dya (suffix) leave "yu" (a word, 'ask') when the suffix goes: no analysis.
    ids, oov = _retrieve_stems("yu-dya")

    assert ids == [] and [w.term for w in oov] == ["yu-dya"]


# --- data-aware punctuation ------------------------------------------------

def test_modifier_letters_are_punctuation_unless_the_language_uses_them():
    assert [s.lemma for s in foreign_parser.parse("ʼdogʼs.")] == ["dogʼs"]  # only the edges are stripped
    assert [s.lemma for s in foreign_parser.parse("ʼdogʼs.", letters={"ʼ"})] == ["ʼdogʼs"]
    assert [s.lemma for s in foreign_parser.parse("(go), no-ndik!")] == ["go", "no-ndik"]


# --- reverse rule selection (SCRUM-160, no DB) ---------------------------------

def _r(key, kind, doc):
    return GrammarRule(rule_key=key, kind=kind, concept_tags=[], doc=doc, source_hash="h")


REVERSE_RULES = [
    _r("TYPOLOGY", "typology", {}),
    _r("ORTHOGRAPHY", "orthography", {"ipa_to_spelling": [["ʧ", "ch"]]}),
    _r("CONV.X", "convention", {"rule": "x"}),
    _r("VERB.PRESENT.1SG", "affix", {"allomorphs": [{"ipa": "ʧa", "position": "prefix"}]}),
    _r("NOUN.PLURAL", "affix", {"allomorphs": [{"ipa": "otna", "position": "prefix"}]}),
    _r("VERB.FUTURE", "particle", {"allomorphs": [{"ipa": "mba", "position": "before_verb"}]}),
    _r("PRON.SET", "pronoun_set", {"1SG": {"nom": "kid", "acc": "ndik"}}),
    _r("COLLISION.ʧa", "collision", {"ipa": "ʧa", "lexemes": ["cha 'nine'"], "affix_rules": ["VERB.PRESENT.1SG"]}),
]


def test_reverse_rules_follow_the_removed_affixes_and_the_words():
    chosen = router.select_reverse_rules(REVERSE_RULES, ["kid", "mba", "chainbudn"], {("prefix", "cha")})

    assert [r.rule_key for r in chosen] == ["TYPOLOGY", "ORTHOGRAPHY", "CONV.X", "VERB.PRESENT.1SG",
                                           "VERB.FUTURE", "PRON.SET", "COLLISION.ʧa"]


def test_reverse_rules_fall_back_to_all_when_nothing_matches():
    assert router.select_reverse_rules(REVERSE_RULES, ["yald"], set()) == REVERSE_RULES


def test_split_affixes_names_the_prefix_and_suffix_removed():
    assert router._split_affixes("cha-inbudn", "inbudn", ["cha"], []) == {("prefix", "cha")}
    assert router._split_affixes("uchteots", "uchte", [], ["ots"]) == {("suffix", "ots")}


# --- word analysis for the reverse prompt (SCRUM-160, no DB) -------------------

def test_analysis_line_names_the_affix_rules_or_an_unknown_stem():
    keys = {("prefix", "ge"): ["VERB.PRESENT.3SG"], ("suffix", "ots"): ["DER.NOUN.TO.VERB"]}

    assert router.analysis_line("getsendots", "tsend", {("prefix", "ge"), ("suffix", "ots")}, keys) == \
        "getsendots = ge- [VERB.PRESENT.3SG] + tsend + -ots [DER.NOUN.TO.VERB]"
    assert router.analysis_line("gexyzq", None, {("prefix", "ge")}, keys) == \
        'gexyzq = ge- [VERB.PRESENT.3SG] + unknown stem "xyzq"'


def test_retrieve_foreign_collects_stem_and_partial_analyses(monkeypatch):
    rules = [_r("ORTHOGRAPHY", "orthography", {"ipa_to_spelling": []}),
             _r("VERB.PRESENT.3SG", "affix", {"allomorphs": [{"ipa": "ge", "position": "prefix"}]})]
    found = {"mba": ["should"]}
    monkeypatch.setattr(router.dictionary_service, "lookup_by_spelling",
                        lambda spelling, *, lang, conn: [type("L", (), {"lexeme_id": 1})()] if spelling in found else [])
    analyses = []

    ids, oov = router.retrieve_foreign(foreign_parser.parse("gemba gexyzq"), "yopowi", None, rules,
                                       analyses=analyses)

    assert ids == [1] and [w.term for w in oov] == ["gexyzq"]
    assert analyses == ["gemba = ge- [VERB.PRESENT.3SG] + mba", 'gexyzq = ge- [VERB.PRESENT.3SG] + unknown stem "xyzq"']


def test_reverse_prompt_shows_the_word_analysis(monkeypatch):
    from app.prompting import builder

    monkeypatch.setattr(builder.dictionary_service, "get_lang_name", lambda lang: "Yopowi")
    monkeypatch.setattr(builder.grammar_service, "get_rules_by_kind", lambda kind, lang: [])
    bundle = builder.build_prompt("Gemba.", "target_to_en", "rag", "yopowi", words=[], rules=[],
                                  analyses=["gemba = ge- [VERB.PRESENT.3SG] + mba"])

    assert "## Word analysis" in bundle.messages[1].content
    assert "gemba = ge- [VERB.PRESENT.3SG] + mba" in bundle.messages[1].content
