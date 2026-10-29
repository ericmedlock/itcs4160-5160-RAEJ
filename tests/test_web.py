"""Tests for the web pages: the sentence page at / and the word lookup at /lookup."""

from fastapi.testclient import TestClient

from app.api import routes as api
from app.controller import translator
from app.llm.base import LLMClient, LLMReply
from app.main import app
from app.models.schemas import Lexeme, TranslationResult, WordUsed
from app.prompting import builder

client = TestClient(app)


def test_root_serves_the_sentence_page() -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    page = response.text
    assert '<textarea id="text"' in page and 'maxlength="500"' in page
    assert 'fetch("/api/translate"' in page
    assert 'direction: "en_to_target", lang: "yopowi"' in page
    assert 'href="/lookup"' in page


def test_sentence_page_has_no_mode_selector_and_no_unescaped_output() -> None:
    page = client.get("/").text

    assert "<select" not in page and 'name="mode"' not in page and "mode:" not in page
    assert "prompt_version" not in page
    assert "innerHTML" not in page  # LLM output goes in with textContent only


def test_lookup_serves_the_word_page_and_posts_to_translate() -> None:
    response = client.get("/lookup")

    assert response.status_code == 200
    assert '<form method="post" action="/translate">' in response.text
    assert '<select id="word" name="word">' in response.text


class FakeLLM(LLMClient):
    provider, model = "lmstudio", "fake"

    def generate(self, messages):
        return LLMReply('{"translation": "Yald.", "unknown_words": [], "notes": ""}', "fake")


def test_translator_fills_words_with_spelling_and_gloss(monkeypatch) -> None:
    monkeypatch.setattr(builder.dictionary_service, "get_lang_name", lambda lang: "Yopowi")
    monkeypatch.setattr(builder.grammar_service, "get_rules_by_kind", lambda kind, lang: [])
    words = [Lexeme(spelling="gakhku", ipa="x", pos_code="v", raw_english="drink", sense_count=1, source_row_hash="h"),
             Lexeme(spelling="yald", ipa="x", pos_code="n", raw_english="water; rain; shower", sense_count=3,
                    source_row_hash="h")]
    run = translator.translate("Water.", "en_to_target", words, [], lang="yopowi", llm=FakeLLM())

    assert run.result.words == [WordUsed(spelling="gakhku", gloss="drink"),
                                WordUsed(spelling="yald", gloss="water; rain; shower")]
    assert run.result.words_used == ["gakhku", "yald"]  # unchanged alongside words


def test_api_response_carries_words(monkeypatch) -> None:
    result = TranslationResult(translated_text="Yald.", direction="en_to_target", words_used=["yald"],
                               words=[WordUsed(spelling="yald", gloss="water; rain; shower")])
    monkeypatch.setattr(api.dictionary_service, "get_lang_name", lambda lang: "Yopowi")
    monkeypatch.setattr(api, "get_llm_client", lambda: FakeLLM())
    monkeypatch.setattr(api.pipeline, "route", lambda request, *, llm: result)
    response = client.post("/api/translate", json={"text": "Water.", "direction": "en_to_target", "lang": "yopowi"})

    assert response.status_code == 200
    assert response.json()["words"] == [{"spelling": "yald", "gloss": "water; rain; shower"}]
