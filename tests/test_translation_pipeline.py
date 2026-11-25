"""Tests for the translation pipeline (app.controller.router.route), both directions.

A fake LLM and monkeypatched lookups, so no LLM and no database are needed,
except the fact_translation test at the end: it re-creates every table, so
it only runs when RAEJ_TEST_DSN points at a throwaway database, e.g.
    RAEJ_TEST_DSN="host=localhost port=5432 user=admin password=changeme dbname=raej_test"
Never point it at the database you use for development.
"""

import os
import re
import sys
import time
from datetime import date
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from app.controller import router, translator
from app.llm import client as llm_client
from app.llm.base import LLMClient, LLMError, LLMReply
from app.models.schemas import GrammarRule, Lexeme, TranslationRequest
from app.prompting import builder
from app.services import analytics_service
from app.services.vector_service import Candidate

SENTENCE = "My mother will buy a blue umbrella."

LEXEMES = {
    1: Lexeme(lexeme_id=1, spelling="kigch", ipa="x", pos_code="pron", raw_english="my", sense_count=1, source_row_hash="h"),
    2: Lexeme(lexeme_id=2, spelling="al", ipa="x", pos_code="n", raw_english="mother", sense_count=1, source_row_hash="h"),
    3: Lexeme(lexeme_id=3, spelling="gelub", ipa="x", pos_code="v", raw_english="buy", sense_count=1, source_row_hash="h"),
    4: Lexeme(lexeme_id=4, spelling="akhu", ipa="x", pos_code="n", raw_english="umbrella", sense_count=1, source_row_hash="h"),
}
RULES = [
    GrammarRule(rule_key="TYPOLOGY", kind="typology", concept_tags=[], doc={"word_order": "S-V-IO-O"}, source_hash="h"),
    GrammarRule(rule_key="VERB.FUTURE", kind="particle", concept_tags=["verb", "future"], doc={"allomorphs": [{"ipa": "ᵐba"}]}, source_hash="h"),
]
# English lemma -> lexeme id. "blue" has no match, so it is an unknown word.
VECTOR_HITS = {"mother": 2, "buy": 3, "umbrella": 4}
EXACT_HITS = {"my": 1}
GOOD_REPLY = '{"translation": "Kigch al mba gelub akhu.", "unknown_words": ["blue"], "notes": ""}'


class FakeLLM(LLMClient):
    provider = "lmstudio"
    model = "fake-model"

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def generate(self, messages):
        self.calls.append(messages)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return LLMReply(text=reply, model="fake-model-1.0", tokens_in=600, tokens_out=40)


class FakeConn:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def close(self):
        pass


@pytest.fixture
def pipeline(monkeypatch):
    """Patch every lookup and the logger; returns what the pipeline asked for."""
    seen = {"vector": [], "vector_fill": [], "exact": [], "logged": []}

    def fake_semantic_search(query_text, *, lang, conn, top_k, fill_with_vectors):
        seen["vector"].append(query_text)
        seen["vector_fill"].append(fill_with_vectors)
        if query_text not in VECTOR_HITS:
            return []
        word = LEXEMES[VECTOR_HITS[query_text]]
        return [Candidate(0, word.lexeme_id, word.spelling, word.pos_code, query_text, 1, "vulgar", 1.0)]

    def fake_lookup_by_gloss(english, *, lang, conn):
        seen["exact"].append(english)
        return [(LEXEMES[EXACT_HITS[english]], None)] if english in EXACT_HITS else []

    def fake_log(conn, **row):
        seen["logged"].append(row)
        return 1

    monkeypatch.setattr(router.db, "connect", FakeConn)
    monkeypatch.setattr(router, "semantic_search", fake_semantic_search)
    monkeypatch.setattr(router.dictionary_service, "lookup_by_gloss", fake_lookup_by_gloss)
    monkeypatch.setattr(router.dictionary_service, "get_lexemes_by_ids",
                        lambda ids, lang: [LEXEMES[i] for i in sorted(ids)])
    monkeypatch.setattr(router.grammar_concepts, "select_rules", lambda text, lang, llm=None: list(RULES))
    monkeypatch.setattr(builder.dictionary_service, "get_lang_name", lambda lang: "Yopowi")
    monkeypatch.setattr(builder.grammar_service, "get_rules_by_kind", lambda kind, lang: [])
    monkeypatch.setattr(router.analytics_service, "log_translation", fake_log)
    return seen


def _route(llm, text=SENTENCE, source_lang="en", **kw):
    return router.route(TranslationRequest(source_text=text, source_lang=source_lang, target_lang="yopowi"),
                        llm=llm, **kw)


def test_text_without_letters_or_digits_is_a_no_words_fallback_without_an_llm_call(pipeline) -> None:
    llm = FakeLLM(GOOD_REPLY)
    result = _route(llm, text="?!...")

    assert result.is_fallback and result.fallback_code == "no_words"
    assert result.fallback_reason == "Nothing to translate: enter some words."
    assert llm.calls == []


def test_full_flow_returns_translation_words_and_rules(pipeline) -> None:
    llm = FakeLLM(GOOD_REPLY)
    result = _route(llm)

    assert result.translated_text == "Kigch al mba gelub akhu [UNK:blue]."
    assert result.direction == "en_to_target" and not result.is_fallback
    assert result.words_used == ["kigch", "al", "gelub", "akhu"]
    assert result.rules_used == ["TYPOLOGY", "VERB.FUTURE"]
    assert result.unknown_words == ["blue"]
    assert result.latency_ms is not None and result.latency_ms >= 0
    user = llm.calls[0][1].content
    assert "buy → gelub [v: buy]" in user and user.endswith(SENTENCE)


def test_retrieval_exact_matches_articles_but_not_the_future_modal(pipeline) -> None:
    result = _route(FakeLLM(GOOD_REPLY))

    assert pipeline["vector"] == ["mother", "buy", "blue", "umbrella"]
    # SCRUM-159: function words are looked up first; "will" is not, the grammar has a future rule.
    assert pipeline["exact"] == ["my", "a"]
    handled = {row.word: row.handling for row in result.lookups}
    assert handled["will"] == handled["a"] == "skipped (by design)"  # no entry: grammar-handled, not unknown


def test_router_vector_lookup_does_not_fill_with_vectors(pipeline) -> None:
    # SCRUM-124: fill stays off in the pipeline until its own before/after eval.
    _route(FakeLLM(GOOD_REPLY))

    assert pipeline["vector_fill"] and set(pipeline["vector_fill"]) == {False}


def test_auxiliary_be_have_are_skipped_but_open_class_misses_are_unknown(pipeline) -> None:
    result = _route(FakeLLM('{"translation": "x", "unknown_words": [], "notes": ""}'),
                    text="The dogs have been big.")

    assert pipeline["vector"] == ["dog", "big"]
    assert pipeline["exact"] == ["the"]  # the article is looked up; the auxiliaries are not
    assert result.unknown_words == ["dogs", "big"]


def test_prepositions_and_conjunctions_are_exact_matched_only(pipeline) -> None:
    _route(FakeLLM(GOOD_REPLY), text="We sleep in the house and eat because we can.")

    assert pipeline["exact"] == ["we", "in", "the", "and", "because", "can"]
    assert pipeline["vector"] == ["sleep", "house", "eat"]


@pytest.mark.parametrize("error, code, reason", [
    (RuntimeError("Embedding request failed for lmstudio/nomic."), "retrieval_unavailable",
     "Retrieval unavailable: RuntimeError"),
    (ValueError("Calibrate SIMILARITY_THRESHOLD, or pass threshold=-1.0 for exploration"), "config_error",
     "Configuration error: Calibrate SIMILARITY_THRESHOLD, or pass threshold=-1.0 for exploration"),
])
def test_embedding_failure_gives_error_result_not_crash(pipeline, monkeypatch, error, code, reason) -> None:
    def broken_search(query_text, **kw):
        raise error

    monkeypatch.setattr(router, "semantic_search", broken_search)
    llm = FakeLLM()
    result = _route(llm)

    assert result.is_fallback and result.translated_text == ""
    assert (result.fallback_code, result.fallback_reason) == (code, reason)
    assert llm.calls == [] and pipeline["logged"] == []


def test_database_down_gives_error_result_not_crash(pipeline, monkeypatch) -> None:
    import psycopg2

    def no_db():
        raise psycopg2.OperationalError("connection to server at localhost failed")

    monkeypatch.setattr(router.db, "connect", no_db)
    result = _route(FakeLLM())

    assert result.is_fallback and result.fallback_code == "retrieval_unavailable"
    assert result.fallback_reason == "Retrieval unavailable: OperationalError"  # no host


def test_missing_llm_setting_is_a_config_error_not_a_crash(pipeline, monkeypatch) -> None:
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.setattr(router, "get_llm_client", llm_client.get_llm_client)
    result = router.route(TranslationRequest(source_text=SENTENCE, source_lang="en", target_lang="yopowi"))

    assert result.is_fallback and result.fallback_code == "config_error"
    assert result.fallback_reason == "Configuration error: Set LLM_MODEL to the model to use (see .env.example)"
    assert pipeline["vector"] == []  # fails before any retrieval


def test_every_call_is_logged(pipeline) -> None:
    result = _route(FakeLLM(GOOD_REPLY))

    [row] = pipeline["logged"]
    assert row["provider"] == "lmstudio" and row["model_name"] == "fake-model-1.0"
    assert row["prompt_version"] == "v1" and row["template_hash"] == builder.template_hash("v1", guided=True)
    assert row["direction"] == "en_to_target" and row["source_text"] == SENTENCE
    assert row["output_text"] == result.translated_text and row["latency_ms"] == result.latency_ms
    assert (row["tokens_in"], row["tokens_out"], row["oov_count"]) == (600, 40, 1)


def test_llm_unreachable_gives_error_result_not_crash(pipeline) -> None:
    result = _route(FakeLLM(LLMError("lmstudio: APIConnectionError")))

    assert result.is_fallback and result.translated_text == ""
    assert result.fallback_code == "llm_unavailable"
    assert result.fallback_reason == "LLM unavailable: lmstudio: APIConnectionError"
    assert result.words_used == ["kigch", "al", "gelub", "akhu"]
    [row] = pipeline["logged"]
    assert row["output_text"] is None and row["model_name"] == "fake-model"


def test_empty_translation_is_retried_once_then_falls_back(pipeline) -> None:
    llm = FakeLLM('{"translation": "", "unknown_words": [], "notes": ""}',
                  '{"translation": "   ", "unknown_words": [], "notes": ""}')
    result = _route(llm)

    assert len(llm.calls) == 2
    assert result.is_fallback and result.fallback_code == "empty_translation"
    assert result.translated_text == ""
    assert "empty translation" in result.fallback_reason


def test_empty_translation_then_a_good_reply_uses_the_good_reply(reverse) -> None:
    llm = FakeLLM('{"translation": "", "unknown_words": [], "notes": ""}', REVERSE_REPLY)
    result = _route_reverse(llm)

    assert len(llm.calls) == 2
    assert not result.is_fallback and result.translated_text.strip()


def test_bad_json_is_retried_once_then_falls_back(pipeline) -> None:
    llm = FakeLLM("I think it is Kigch al...", "still not json")
    result = _route(llm)

    assert len(llm.calls) == 2
    assert result.is_fallback and result.fallback_reason == "LLM reply was not valid JSON after 2 attempts"
    assert result.fallback_code == "llm_bad_reply"
    assert pipeline["logged"][0]["tokens_in"] == 1200


def test_bad_json_then_good_json_succeeds(pipeline) -> None:
    llm = FakeLLM('{"translation": ', GOOD_REPLY)
    result = _route(llm)

    assert len(llm.calls) == 2 and result.translated_text == "Kigch al mba gelub akhu [UNK:blue]."


def test_logging_failure_warns_and_still_returns_result(pipeline, monkeypatch, caplog) -> None:
    def broken_log(conn, **row):
        raise ValueError("Unknown language: 'yopowi'")

    monkeypatch.setattr(router.analytics_service, "log_translation", broken_log)
    result = _route(FakeLLM(GOOD_REPLY))

    assert result.translated_text == "Kigch al mba gelub akhu [UNK:blue]."
    assert "fact_translation not written" in caplog.text


def test_neither_side_english_is_unsupported(pipeline) -> None:
    # SCRUM-130: Yopowi -> English works now; a pair with no English side doesn't.
    result = _route(FakeLLM(), text="Kid mba chagakhku yald.", source_lang="yopowi")

    assert result.is_fallback and "to or from English" in result.fallback_reason
    assert result.fallback_code == "unsupported_direction"
    assert pipeline["logged"] == []


# --- SCRUM-130: Yopowi -> English (target_to_en) ------------------------------

COLLISION = GrammarRule(rule_key="COLLISION.MBA", kind="collision", concept_tags=["collision"],
                        doc={"ipa": "ᵐba", "affix_rules": ["VERB.FUTURE"], "lexemes": ["mba"]}, source_hash="h")
REVERSE_REPLY = '{"translation": "My mother will buy an umbrella.", "unknown_words": ["gelub"], "notes": ""}'


@pytest.fixture
def reverse(pipeline, monkeypatch):
    """Whole-spelling lookups for the reverse path: al, kigch, akhu are words; gelub is not."""
    spellings = {"al": 2, "kigch": 1, "akhu": 4}
    pipeline["spelling"] = []

    def fake_lookup_by_spelling(word, *, lang, conn):
        pipeline["spelling"].append(word)
        return [LEXEMES[spellings[word]]] if word in spellings else []

    monkeypatch.setattr(router.dictionary_service, "lookup_by_spelling", fake_lookup_by_spelling)
    monkeypatch.setattr(router.grammar_service, "get_all_rules", lambda lang: [*RULES, COLLISION])
    return pipeline


def _route_reverse(llm, text="Al kigch gelub akhu.", **kw):
    return router.route(TranslationRequest(source_text=text, source_lang="yopowi", target_lang="en"),
                        llm=llm, **kw)


def test_reverse_translates_with_all_rules_and_logs_its_direction(reverse) -> None:
    llm = FakeLLM(REVERSE_REPLY)
    result = _route_reverse(llm)

    assert not result.is_fallback and result.direction == "target_to_en"
    assert result.translated_text == "My mother will buy an umbrella."
    assert result.words_used == ["kigch", "al", "akhu"]  # get_lexemes_by_ids order
    assert result.rules_used == ["TYPOLOGY", "VERB.FUTURE", "COLLISION.MBA"]  # collision notes included
    assert result.unknown_words == ["gelub"]
    system, user = (m.content for m in llm.calls[0])
    assert system.startswith("You translate from Yopowi, a constructed language, into English.")
    assert "## Translate (target_to_en)" in user and user.endswith("Al kigch gelub akhu.")
    assert [row["direction"] for row in reverse["logged"]] == ["target_to_en"]
    assert reverse["logged"][0]["template_hash"] == builder.template_hash("v1", direction="target_to_en")
    assert reverse["vector"] == [] and reverse["exact"] == []  # no English retrieval


def test_reverse_tries_two_word_spellings_before_single_words(reverse) -> None:
    _route_reverse(FakeLLM(REVERSE_REPLY))

    assert reverse["spelling"] == ["al kigch", "al", "kigch gelub", "kigch", "gelub akhu", "gelub", "akhu"]


def test_reverse_with_prompt_v2_is_a_config_error(reverse) -> None:
    llm = FakeLLM()
    result = _route_reverse(llm, prompt_version="v2")

    assert result.is_fallback and result.fallback_code == "config_error"
    assert "v1 only" in result.fallback_reason and result.direction == "target_to_en"
    assert llm.calls == [] and reverse["logged"] == []


def test_reverse_database_down_is_retrieval_unavailable(reverse, monkeypatch) -> None:
    def down(*args, **kwargs):
        raise router.db.DatabaseUnavailable("down")

    monkeypatch.setattr(router.db, "connect", down)
    result = _route_reverse(FakeLLM())

    assert result.fallback_code == "retrieval_unavailable" and result.direction == "target_to_en"


@pytest.mark.parametrize("text, expected", [
    ('{"translation": "Ni ko."}', {"translation": "Ni ko."}),
    ('```json\n{"translation": "Ni ko.", "notes": ""}\n```', {"translation": "Ni ko.", "notes": ""}),
    ('{"translation": 5}', None),
    ("Ni ko.", None),
    # A curly double quote closing the last string before the brace is repaired (once).
    ('{"translation": "Ni ko.", "notes": "them.\u201d}', {"translation": "Ni ko.", "notes": "them."}),
    ('{"translation": "Ni ko.", "notes": "them.\u201c}', {"translation": "Ni ko.", "notes": "them."}),
    # Genuinely broken replies still fail.
    ('{"translation": "Ni ko.", "notes": "them.}', None),
    ('{"translation": "Ni ko." "notes": "x\u201d}', None),
    # Curly quotes inside a string value are left alone.
    ('{"translation": "He said \u201chi\u201d."}', {"translation": "He said \u201chi\u201d."}),
])
def test_parse_reply(text, expected) -> None:
    assert translator.parse_reply(text) == expected


# ---------------------------------------------------------------- LLM client
@pytest.fixture
def llm_env(monkeypatch):
    for name in ("LLM_PROVIDER", "LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL", "LLM_TIMEOUT_SECONDS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LLM_MODEL", "some-model")
    return monkeypatch


@pytest.mark.parametrize("provider, base_url", [
    ("lmstudio", "http://localhost:1234/v1"),
    ("ollama", "http://localhost:11434/v1"),
    ("openai", "https://api.openai.com/v1"),
])
def test_get_llm_client_defaults_per_provider(llm_env, provider, base_url) -> None:
    llm_env.setenv("LLM_PROVIDER", provider)
    llm_env.setenv("LLM_API_KEY", "sk-test")
    llm = llm_client.get_llm_client()

    assert (llm.provider, llm.base_url, llm.model) == (provider, base_url, "some-model")


def test_get_llm_client_defaults_to_lmstudio_and_honors_base_url(llm_env) -> None:
    llm_env.setenv("LLM_BASE_URL", "http://other-host:8080/v1")
    llm = llm_client.get_llm_client()

    assert (llm.provider, llm.base_url) == ("lmstudio", "http://other-host:8080/v1")


def test_ollama_needs_no_key(llm_env) -> None:
    llm_env.setenv("LLM_PROVIDER", "ollama")

    assert llm_client.get_llm_client().provider == "ollama"


@pytest.mark.parametrize("env, message", [
    ({"LLM_PROVIDER": "anthropic"}, "Unknown LLM_PROVIDER"),
    ({"LLM_MODEL": ""}, "Set LLM_MODEL"),
    ({"LLM_PROVIDER": "openai"}, "needs LLM_API_KEY"),
])
def test_get_llm_client_rejects_bad_config(llm_env, env, message) -> None:
    for name, value in env.items():
        llm_env.setenv(name, value)

    with pytest.raises(ValueError, match=message):
        llm_client.get_llm_client()


def test_unreachable_server_raises_llm_error(llm_env) -> None:
    llm_env.setenv("LLM_BASE_URL", "http://127.0.0.1:9/v1")  # discard port: nothing listens
    llm_env.setenv("LLM_TIMEOUT_SECONDS", "2")

    with pytest.raises(LLMError) as raised:
        llm_client.get_llm_client().generate([HumanMessage("ping")])

    assert re.fullmatch(r"lmstudio: \w+Error", str(raised.value))  # provider + error type, no URL
    assert "127.0.0.1" not in str(raised.value)


def test_reasoning_markup_is_stripped(llm_env, monkeypatch) -> None:
    llm = llm_client.get_llm_client()
    reply = AIMessage(content='<think>hmm</think>{"translation": "Ni ko."}',
                      response_metadata={"model_name": "qwen3:8b"},
                      usage_metadata={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15})
    monkeypatch.setattr(type(llm._chat_model), "invoke", lambda self, messages: reply)

    assert llm.generate([]) == LLMReply('{"translation": "Ni ko."}', "qwen3:8b", 10, 5)


# ---------------------------------------------------------------- database
DSN = os.getenv("RAEJ_TEST_DSN")


@pytest.mark.skipif(not DSN, reason="set RAEJ_TEST_DSN to a throwaway database")
def test_log_translation_writes_fact_row_and_upserts_dims() -> None:
    psycopg2 = pytest.importorskip("psycopg2")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "db"))
    import init_db as idb

    conn = psycopg2.connect(DSN)
    try:
        assert idb.init_db(conn, assume_yes=True) == 0
        with conn, conn.cursor() as cur:
            cur.execute("INSERT INTO lang (code, name) VALUES ('yopowi', 'Yopowi')")
            # The schema file must stay re-runnable on an existing database.
            cur.execute((Path(idb.DB_DIR) / "analytics_schema.sql").read_text(encoding="utf-8"))
        row = dict(lang="yopowi", provider="ollama", model_name="qwen3:8b", prompt_version="v1",
                   template_hash="abc", direction="en_to_target", source_text=SENTENCE,
                   output_text="Kigch al mba gelub akhu.", latency_ms=1234, tokens_in=600,
                   tokens_out=40, oov_count=1, day=date(2026, 10, 28))
        with conn:
            first = analytics_service.log_translation(conn, **row)
        with conn:
            second = analytics_service.log_translation(conn, **row)
        with conn:
            analytics_service.log_translation(conn, **{**row, "template_hash": "def"})
        with conn, conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM dim_model")
            assert cur.fetchone()[0] == 1
            cur.execute("SELECT version, template_hash FROM dim_prompt ORDER BY prompt_id")
            assert cur.fetchall() == [("v1", "abc"), ("v1", "def")]
            cur.execute("SELECT date_key, direction, retrieval_enabled, output_text, latency_ms, "
                        "tokens_in, tokens_out, oov_count FROM fact_translation WHERE translation_id = %s",
                        (first,))
            assert cur.fetchone() == (20261028, "en_to_target", True, "Kigch al mba gelub akhu.",
                                      1234, 600, 40, 1)
        assert second != first
        with pytest.raises(ValueError, match="Unknown language"), conn:
            analytics_service.log_translation(conn, **{**row, "lang": "nope"})
    finally:
        conn.close()


# ---------------------------------------------------------------- temperature, grammar format (SCRUM-129)
def test_llm_temperature_is_passed_when_set(llm_env) -> None:
    llm_env.setenv("LLM_TEMPERATURE", "0")
    llm = llm_client.get_llm_client()

    assert llm.temperature == 0.0 and llm._chat_model.temperature == 0.0


def test_llm_temperature_unset_sends_none(llm_env) -> None:
    llm_env.delenv("LLM_TEMPERATURE", raising=False)
    llm = llm_client.get_llm_client()

    assert llm.temperature is None and llm._chat_model.temperature is None


def test_bad_llm_temperature_names_the_setting_not_the_value(llm_env) -> None:
    llm_env.setenv("LLM_TEMPERATURE", "warm-ish")

    with pytest.raises(ValueError) as raised:
        llm_client.get_llm_client()
    assert str(raised.value) == "LLM_TEMPERATURE must be a number"


def test_bad_grammar_format_is_a_config_error_before_retrieval(pipeline, monkeypatch) -> None:
    monkeypatch.setenv("PROMPT_GRAMMAR_FORMAT", "yaml")
    result = _route(FakeLLM())

    assert result.fallback_code == "config_error"
    assert result.fallback_reason == "Configuration error: PROMPT_GRAMMAR_FORMAT must be text or json"
    assert pipeline["vector"] == []


# SCRUM-137: evidence fields (lookups, rules, gold).

def test_lookups_record_how_each_word_was_handled(pipeline) -> None:
    result = _route(FakeLLM('{"translation": "x", "unknown_words": [], "notes": ""}'), text="today was great")

    rows = {row.word: row for row in result.lookups}
    assert [row.word for row in result.lookups] == ["today", "was", "great"]
    assert rows["was"].lemma == "be" and rows["was"].handling == "skipped (by design)"
    assert rows["great"].handling == "no match" and rows["great"].found == []


def test_lookups_cover_exact_vector_repeat_and_numerals(pipeline, monkeypatch) -> None:
    def search(query_text, *, lang, conn, top_k, fill_with_vectors):
        if query_text == "mother":  # exact gloss match: score 1.0
            return [Candidate(0, 2, "al", "n", "mother", 1, "vulgar", 1.0)]
        if query_text == "umbrella":  # vector matches: cosine scores
            return [Candidate(0, 4, "akhu", "n", "parasol", 1, "vulgar", 0.81),
                    Candidate(0, 3, "gelub", "n", "shade", 1, "vulgar", 0.72)]
        return []
    monkeypatch.setattr(router, "semantic_search", search)

    result = _route(FakeLLM(GOOD_REPLY), text="My mother saw an umbrella and two cats; my mother left.")

    handled = [(row.word, row.handling) for row in result.lookups]
    assert handled[:5] == [("My", "exact match"), ("mother", "exact match"), ("saw", "no match"),
                           ("an", "skipped (by design)"), ("umbrella", "vector match")]
    # SCRUM-160: numerals are exact-gloss looked up (no entry in this fake dictionary)
    assert ("two", "no match") in handled and ("mother", "repeat") in handled[5:]
    umbrella = result.lookups[4]
    assert umbrella.score == 0.81 and umbrella.found == ["akhu", "gelub"]
    assert result.lookups[1].score is None and result.lookups[1].found == ["al"]


def test_lookups_do_not_change_the_ids_or_unknown_words(pipeline) -> None:
    result = _route(FakeLLM(GOOD_REPLY))

    assert result.words_used == ["kigch", "al", "gelub", "akhu"]
    assert result.unknown_words == ["blue"]
    assert result.rules_used == ["TYPOLOGY", "VERB.FUTURE"]
    assert result.translated_text == "Kigch al mba gelub akhu [UNK:blue]."


def test_rules_carry_readable_text_and_their_source(pipeline, monkeypatch) -> None:
    convention = GrammarRule(rule_key="CONV.POSS.ORDER", kind="convention", concept_tags=[],
                             doc={"rule": "The possessive word comes first"}, source_hash="h")
    monkeypatch.setattr(router.grammar_concepts, "select_rules", lambda text, lang, llm=None: [*RULES, convention])

    result = _route(FakeLLM(GOOD_REPLY))

    assert [r.rule_key for r in result.rules] == result.rules_used
    by_key = {r.rule_key: r for r in result.rules}
    assert by_key["CONV.POSS.ORDER"].source == "Team convention"
    assert by_key["CONV.POSS.ORDER"].text == "CONV.POSS.ORDER: The possessive word comes first."
    assert by_key["VERB.FUTURE"].source == "Vulgar Lang grammar"
    assert by_key["VERB.FUTURE"].text.startswith("VERB.FUTURE:")


def test_gold_sentence_returns_its_gold_entry_and_others_none(pipeline) -> None:
    gold = _route(FakeLLM(GOOD_REPLY), text="  my mother will buy a blue umbrella at the market ").gold
    other = _route(FakeLLM(GOOD_REPLY)).gold

    assert gold.id == "gs-001" and gold.yo == "Al kigch mba gelub akhu ngolt khablodi chu."
    assert gold.words[0].model_dump() == {"en": "my", "yo": "kigch", "gloss": "my", "rule": ["DET.POSS.1SG"]}
    assert other is None


def test_rules_are_on_llm_fallbacks_too(pipeline) -> None:
    result = _route(FakeLLM("not json", "still not json"))

    assert result.fallback_code == "llm_bad_reply"
    assert [r.rule_key for r in result.rules] == ["TYPOLOGY", "VERB.FUTURE"]


# SCRUM-136: English -> Yopowi sends only the rules select_rules picks for the sentence.

from app.controller import grammar_concepts  # noqa: E402

REAL_SELECT_RULES = grammar_concepts.select_rules  # before the pipeline fixture stubs it

def _rule(key, kind, tags):
    return GrammarRule(rule_key=key, kind=kind, concept_tags=tags, doc={}, source_hash="h")


# A small grammar shaped like the real one: always-on kinds, derivations, tagged rules, conventions, collisions.
GRAMMAR = [
    _rule("TYPOLOGY", "typology", []),
    _rule("ORTHOGRAPHY", "orthography", []),
    _rule("DER.DOER", "derivation", ["derivation"]),
    _rule("VERB.PAST.3SG", "affix", ["verb", "past", "3sg"]),
    _rule("VERB.PRESENT.1SG", "affix", ["verb", "present", "1sg"]),
    _rule("VERB.FUTURE", "particle", ["verb", "future"]),
    _rule("NOUN.PLURAL", "affix", ["noun", "plural"]),
    _rule("PRON.SET", "pronoun_set", ["pronoun"]),
    _rule("POSS.DET.SET", "possessive_set", ["possessive", "determiner"]),
    _rule("CONV.BE.PREDICATIVE_ADJ", "convention", ["verb", "be", "adj", "convention"]),
    _rule("CONV.POSS.ORDER", "convention", ["possessive", "word_order", "convention"]),
    _rule("COLLISION.ji", "collision", ["collision"]),
]


def test_english_sends_exactly_the_selected_rules(pipeline, monkeypatch) -> None:
    service = grammar_concepts.grammar_service
    monkeypatch.setattr(service, "get_rules_by_kind", lambda kind, lang: [r for r in GRAMMAR if r.kind == kind])
    monkeypatch.setattr(service, "get_grammar_rules",
                        lambda tags, lang: [r for r in GRAMMAR if set(tags) <= set(r.concept_tags)])
    monkeypatch.setattr(service, "get_all_rules", lambda lang: GRAMMAR)
    selected = []

    def spy(text, lang, llm=None):  # the real selector, recording what it returned
        rules = REAL_SELECT_RULES(text, lang, llm)
        selected.append((text, llm, rules))
        return rules
    monkeypatch.setattr(router.grammar_concepts, "select_rules", spy)
    llm = FakeLLM('{"translation": "Ndik u kha", "unknown_words": [], "notes": ""}')

    result = _route(llm, text="today was great")

    text, passed_llm, rules = selected[0]
    assert text == "today was great" and passed_llm is llm  # the request's client, not a new one
    assert result.rules_used == [r.rule_key for r in rules]
    assert [r.rule_key for r in result.rules] == result.rules_used  # the evidence panel follows the same list
    assert set(result.rules_used) == {"TYPOLOGY", "ORTHOGRAPHY", "DER.DOER", "VERB.PAST.3SG", "CONV.BE.PREDICATIVE_ADJ"}
    every_non_collision = [r for r in GRAMMAR if r.kind != "collision"]
    assert len(result.rules_used) < len(every_non_collision)


def test_rule_selection_database_error_is_a_retrieval_fallback(pipeline, monkeypatch) -> None:
    def db_down(text, lang, llm=None):
        raise router.db.DatabaseUnavailable("down")
    monkeypatch.setattr(router.grammar_concepts, "select_rules", db_down)

    result = _route(FakeLLM())

    assert result.is_fallback and result.fallback_code == "retrieval_unavailable"


# --- SCRUM-127: mode="full", the full-context baseline -------------------------
FULL_CONTEXT = "## Grammar\nEVERY RULE\n## Dictionary\nEVERY WORD\n"
CONVENTION = GrammarRule(rule_key="CONV.POSS.ORDER", kind="convention", concept_tags=[],
                         doc={"rule": "The possessive word goes after the noun"}, source_hash="h")


@pytest.fixture
def full(pipeline, monkeypatch):
    """Full mode: every rule from the database and the whole context rendered (RAG still works too)."""
    rendered = []

    def fake_render_full_context(lang, fmt="json"):
        rendered.append((lang, fmt))
        return FULL_CONTEXT

    monkeypatch.setattr(router.grammar_service, "get_all_rules", lambda lang: [*RULES, CONVENTION])
    monkeypatch.setattr(builder.render, "render_full_context", fake_render_full_context)
    pipeline["rendered"] = rendered
    return pipeline


@pytest.fixture
def no_retrieval(monkeypatch):
    """Fail the test if anything parses the sentence, looks words up or selects rules."""
    def fail(*args, **kw):
        raise AssertionError("full mode must not retrieve")

    for target, name in [(router.english_parser, "parse"), (router.foreign_parser, "parse"),
                         (router.grammar_concepts, "select_rules"), (router, "retrieve"),
                         (router, "retrieve_foreign")]:
        monkeypatch.setattr(target, name, fail)


def test_full_mode_sends_the_whole_context_without_retrieval(full, no_retrieval) -> None:
    llm = FakeLLM(GOOD_REPLY)
    result = _route(llm, mode="full")

    assert not result.is_fallback and result.mode == "full"
    assert result.translated_text == "Kigch al mba gelub akhu [UNK:blue]."
    user = llm.calls[0][1].content
    assert user.startswith(FULL_CONTEXT) and user.endswith(SENTENCE)
    assert full["rendered"] == [("yopowi", "text")]
    assert full["vector"] == [] and full["exact"] == []
    # The whole dictionary is in the prompt, so no word list; every rule is listed.
    assert result.words_used == [] and result.words == [] and result.lookups == []
    assert result.rules_used == ["TYPOLOGY", "VERB.FUTURE", "CONV.POSS.ORDER"]


def test_forward_rag_has_guided_instructions_and_full_keeps_the_plain_ones(full) -> None:
    # English -> target RAG groups the dictionary by English word and says when [UNK] is allowed;
    # full mode has no per-word lookups, so it keeps the original instructions (template_hash too).
    rag_llm, full_llm = FakeLLM(GOOD_REPLY), FakeLLM(GOOD_REPLY)
    _route(rag_llm)
    _route(full_llm, mode="full")

    assert "use exactly one candidate per English word" in rag_llm.calls[0][0].content
    assert full_llm.calls[0][0].content == builder.SYSTEM_TEMPLATE.replace("{lang_name}", "Yopowi").replace("{{", "{").replace("}}", "}")
    rag_row, full_row = full["logged"]
    assert rag_row["template_hash"] == builder.template_hash("v1", guided=True)
    assert full_row["template_hash"] == builder.template_hash("v1")


def test_retrieval_enabled_is_logged_true_for_rag_and_false_for_full(full) -> None:
    _route(FakeLLM(GOOD_REPLY))
    _route(FakeLLM(GOOD_REPLY), mode="full")

    assert [row["retrieval_enabled"] for row in full["logged"]] == [True, False]
    assert full["logged"][1]["oov_count"] == 0


def test_full_mode_works_target_to_en_with_the_reverse_template(full, no_retrieval) -> None:
    llm = FakeLLM('{"translation": "My mother will buy an umbrella.", "unknown_words": [], "notes": ""}')
    result = router.route(TranslationRequest(source_text="Al kigch gelub akhu.", source_lang="yopowi",
                                             target_lang="en"), mode="full", llm=llm)

    assert not result.is_fallback and result.direction == "target_to_en" and result.mode == "full"
    assert llm.calls[0][0].content.startswith("You translate from Yopowi")
    assert llm.calls[0][1].content.startswith(FULL_CONTEXT)
    assert full["logged"][0]["direction"] == "target_to_en" and full["logged"][0]["retrieval_enabled"] is False


def test_full_mode_target_to_en_still_allows_only_v1(full) -> None:
    llm = FakeLLM()
    result = router.route(TranslationRequest(source_text="Al kigch.", source_lang="yopowi", target_lang="en"),
                          mode="full", prompt_version="v2", llm=llm)

    assert result.fallback_code == "config_error" and llm.calls == []


def test_unknown_mode_is_a_config_error_before_any_work(full) -> None:
    llm = FakeLLM()
    result = _route(llm, mode="hybrid")

    assert result.is_fallback and result.fallback_code == "config_error"
    assert "mode must be rag or full" in result.fallback_reason
    assert llm.calls == [] and full["logged"] == []


def test_full_mode_database_down_is_a_retrieval_fallback(full, monkeypatch) -> None:
    def down(lang):
        raise router.db.DatabaseUnavailable("down")

    monkeypatch.setattr(router.grammar_service, "get_all_rules", down)
    result = _route(FakeLLM(), mode="full")

    assert result.fallback_code == "retrieval_unavailable"


def test_rag_results_say_rag(pipeline) -> None:
    assert _route(FakeLLM(GOOD_REPLY)).mode == "rag"


def test_log_translation_passes_retrieval_enabled_to_the_fact_row() -> None:
    """No database: a fake cursor records the parameters of the fact INSERT."""
    class Cursor:
        def __init__(self):
            self.calls = []

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def execute(self, sql, params):
            self.calls.append((sql, params))

        def fetchone(self):
            return (7,)

    class Conn:
        def __init__(self):
            self.cur = Cursor()

        def cursor(self):
            return self.cur

    rows = {}
    for enabled in (True, False):
        conn = Conn()
        analytics_service.log_translation(
            conn, lang="yopowi", provider="lmstudio", model_name="m", prompt_version="v1", template_hash="h",
            direction="en_to_target", source_text="s", output_text="o", latency_ms=1, tokens_in=2,
            tokens_out=3, oov_count=0, retrieval_enabled=enabled, day=date(2026, 11, 19))
        sql, params = conn.cur.calls[-1]
        assert "retrieval_enabled" in sql and "TRUE" not in sql
        rows[enabled] = params
    assert rows[True][2] is True and rows[False][2] is False


# ---------------------------------------------------------------- determiners, interjections, unknown words, seed
def test_determiners_and_interjections_are_exact_matched_and_misses_are_unknown(pipeline) -> None:
    result = _route(FakeLLM(GOOD_REPLY), text="Hello, every dog sleeps.")

    assert pipeline["exact"] == ["hello", "every"]  # by part of speech, no word list
    assert result.lookup_misses[:2] == ["Hello", "every"]
    assert [(r.word, r.handling) for r in result.lookups][:2] == [("Hello", "no match"), ("every", "no match")]


def test_unknown_words_are_split_and_de_duplicated_ignoring_case(pipeline) -> None:
    reply = '{"translation": "x", "unknown_words": ["BLUE", "Hello", "hello"], "notes": ""}'
    result = _route(FakeLLM(reply))  # lookup misses "blue"

    assert result.lookup_misses == ["blue"]
    assert result.model_flagged == ["Hello"]
    assert result.unknown_words == ["blue", "Hello"]


def test_llm_seed_defaults_to_42_and_is_sent(llm_env) -> None:
    llm_env.delenv("LLM_SEED", raising=False)
    llm = llm_client.get_llm_client()

    assert llm.seed == 42 and llm._chat_model.seed == 42


def test_llm_seed_comes_from_the_environment(llm_env) -> None:
    llm_env.setenv("LLM_SEED", "7")

    assert llm_client.get_llm_client()._chat_model.seed == 7


def test_bad_llm_seed_names_the_setting_not_the_value(llm_env) -> None:
    llm_env.setenv("LLM_SEED", "lucky")

    with pytest.raises(ValueError) as raised:
        llm_client.get_llm_client()
    assert str(raised.value) == "LLM_SEED must be an integer"


def test_guided_prompt_groups_candidates_by_english_word_and_lists_skipped_and_missing(pipeline) -> None:
    llm = FakeLLM(GOOD_REPLY)
    _route(llm, text="My mother will buy a blue umbrella.")
    user = llm.calls[0][1].content

    assert "mother → al [n: mother]" in user
    assert "## Grammar-handled words" in user and "will, a" in user
    assert user.split("## No dictionary entry")[1].splitlines()[1] == "blue"
    assert llm.calls[0][0].content.count("[UNK:word]") == 1 and "No dictionary entry" in llm.calls[0][0].content


# ---------------------------------------------------------------- output check in the pipeline
ORTHO = GrammarRule(rule_key="ORTHOGRAPHY", kind="orthography", concept_tags=[],
                    doc={"ipa_to_spelling": [["ᵐb", "mb"]]}, source_hash="h")


def test_output_check_fields_report_invented_and_left_out_words(pipeline, monkeypatch) -> None:
    monkeypatch.setattr(router.grammar_concepts, "select_rules", lambda text, lang, llm=None: [*RULES, ORTHO])
    reply = '{"translation": "Kigch al mba zzz akhu.", "unknown_words": ["blue"], "notes": ""}'
    result = _route(FakeLLM(reply))

    assert result.unverified_words == ["zzz"]  # "gelub" (buy) was not used, "zzz" is not from anywhere
    assert result.missing_words == ["buy"]
    assert result.unknown_words == ["blue"]


def test_output_check_retry_is_off_by_default_and_asks_once_when_on(pipeline, monkeypatch) -> None:
    monkeypatch.setattr(router.grammar_concepts, "select_rules", lambda text, lang, llm=None: [*RULES, ORTHO])
    bad = '{"translation": "Kigch al mba zzz akhu.", "unknown_words": [], "notes": ""}'
    good = '{"translation": "Kigch al mba gelub akhu.", "unknown_words": [], "notes": ""}'

    off = FakeLLM(bad)
    _route(off)
    assert len(off.calls) == 1

    monkeypatch.setenv("OUTPUT_CHECK_RETRY", "true")
    on = FakeLLM(bad, good)
    result = _route(on)
    assert len(on.calls) == 2
    assert "zzz" in on.calls[1][-1].content and "buy" in on.calls[1][-1].content
    assert result.translated_text == "Kigch al mba gelub akhu [UNK:blue]." and result.unverified_words == []
    assert result.unverified_words == [] and result.missing_words == []


def test_output_check_is_skipped_in_full_mode_and_reverse(full) -> None:
    result = _route(FakeLLM('{"translation": "anything at all", "unknown_words": [], "notes": ""}'), mode="full")

    assert result.unverified_words == [] and result.missing_words == []


def test_entry_labels_merge_duplicates_and_label_homographs():
    from app.prompting.render import entry_labels

    same = [("gakhku", "v", "drink"), ("gakhku", "v", "drink"), ("yald", "n", "water")]
    assert entry_labels(same) == ["gakhku", "yald"]
    assert entry_labels(same, gloss_arrow=True) == ["gakhku → drink", "yald → water"]
    homographs = [("gakhku", "v", "drink"), ("gakhku", "n", "a drink"), ("gakhku", "v", "drink")]
    assert entry_labels(homographs) == ["gakhku (v: drink)", "gakhku (n: a drink)"]
    assert entry_labels(homographs, gloss_arrow=True) == ["gakhku (v: drink)", "gakhku (n: a drink)"]


def test_function_words_use_entries_of_the_matching_pos_only(pipeline, monkeypatch) -> None:
    can = Lexeme(lexeme_id=90, spelling="khol", ipa="x", pos_code="v", raw_english="can", sense_count=1,
                 source_row_hash="h")
    will = Lexeme(lexeme_id=91, spelling="kiepyo", ipa="x", pos_code="n", raw_english="will", sense_count=1,
                  source_row_hash="h")
    entries = {"can": can, "will": will}
    monkeypatch.setattr(router.dictionary_service, "lookup_by_gloss",
                        lambda english, *, lang, conn: [(entries[english], None)] if english in entries else [])
    monkeypatch.setattr(router.grammar_concepts, "select_rules", lambda text, lang, llm=None: [RULES[0]])

    ids, oov, lookups = router.retrieve(router.english_parser.parse("They can and will not go."), "yopowi",
                                        None, [RULES[0]])

    handled = {row.word: (row.handling, row.found) for row in lookups}
    assert handled["can"] == ("exact match", ["khol"])  # modal -> a verb entry
    assert handled["will"] == ("skipped (by design)", [])  # only a noun entry: wrong POS, grammar-handled
    assert handled["not"] == ("skipped (by design)", [])  # no entry: grammar-handled, not unknown
    assert ids == [90] and not {"can", "will", "not"} & {word.term for word in oov}


def test_derivation_rules_only_when_a_content_word_is_not_an_exact_match_or_a_word_is_derived():
    from app.models.schemas import WordLookup

    exact = WordLookup(word="dog", lemma="dog", pos="NOUN", handling="exact match")
    vector = WordLookup(word="pup", lemma="pup", pos="NOUN", handling="vector match")
    missing_det = WordLookup(word="every", lemma="every", pos="DET", handling="no match")
    plain = Lexeme(spelling="nohisu", ipa="x", pos_code="n", raw_english="dog", sense_count=1, source_row_hash="h")
    derived = plain.model_copy(update={"is_derived": True})

    assert not router.needs_derivation([exact, missing_det], [plain])
    assert router.needs_derivation([exact, vector], [plain])
    assert router.needs_derivation([exact], [derived])


# --- SCRUM-117: per-stage timings in the response -----------------------------

STAGES = {"parse", "rules", "retrieval", "prompt", "llm", "check"}


class SlowLLM(FakeLLM):
    def generate(self, messages):
        time.sleep(0.05)
        return super().generate(messages)


def test_timings_cover_every_stage_and_fit_in_the_latency(pipeline) -> None:
    result = _route(SlowLLM(GOOD_REPLY))

    assert set(result.timings_ms) == STAGES
    assert all(ms >= 0 for ms in result.timings_ms.values())
    assert result.timings_ms["llm"] >= 50  # the 50 ms the model took
    assert sum(result.timings_ms.values()) <= result.latency_ms + 1  # latency_ms is rounded


def test_llm_time_includes_the_retry(pipeline) -> None:
    result = _route(SlowLLM('{"translation": ', GOOD_REPLY))

    assert result.timings_ms["llm"] >= 100


def test_timings_on_an_llm_fallback_and_in_the_reverse_direction(reverse) -> None:
    assert set(_route(FakeLLM(LLMError("lmstudio: APIConnectionError"))).timings_ms) == STAGES
    assert set(_route_reverse(FakeLLM(REVERSE_REPLY)).timings_ms) == STAGES


def test_no_timings_when_the_request_fails_before_the_llm(pipeline, monkeypatch) -> None:
    import psycopg2

    def no_db():
        raise psycopg2.OperationalError("connection to server at localhost failed")

    monkeypatch.setattr(router.db, "connect", no_db)

    assert _route(FakeLLM()).timings_ms is None


# --- Nov 23 demo: every unknown word is tagged [UNK:word] in the English -> target translation ---------------

def _unk_tags(text: str) -> list[str]:
    return [m.casefold() for m in re.findall(r"\[UNK:([^\]]*)\]", text, flags=re.IGNORECASE)]


def test_unknown_word_the_model_dropped_is_put_back_as_unk(pipeline) -> None:
    # GOOD_REPLY lists "blue" as unknown but leaves it out of the translation (what the demo showed).
    result = _route(FakeLLM(GOOD_REPLY))

    assert result.unknown_words == ["blue"]
    assert _unk_tags(result.translated_text) == ["blue"]


def test_unknown_word_left_in_english_is_wrapped_as_unk(pipeline) -> None:
    reply = '{"translation": "Kigch al mba gelub blue akhu.", "unknown_words": ["blue"], "notes": ""}'
    result = _route(FakeLLM(reply))

    assert _unk_tags(result.translated_text) == ["blue"]
    assert "blue" not in re.sub(r"\[UNK:[^\]]*\]", "", result.translated_text, flags=re.IGNORECASE).casefold()


def test_unknown_word_already_tagged_is_not_tagged_twice(pipeline) -> None:
    reply = '{"translation": "Kigch al mba gelub [UNK:blue] akhu.", "unknown_words": ["blue"], "notes": ""}'
    result = _route(FakeLLM(reply))

    assert result.translated_text == "Kigch al mba gelub [UNK:blue] akhu."



def test_refused_request_is_llm_rejected_not_unavailable(pipeline) -> None:
    from app.llm.base import LLMRejected

    result = _route(FakeLLM(LLMRejected("lmstudio: OpenAIInvalidRequestError")))

    assert result.is_fallback and result.fallback_code == "llm_rejected"
    assert result.fallback_reason == "LLM rejected the request: lmstudio: OpenAIInvalidRequestError"
