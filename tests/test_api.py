"""Tests for the JSON API (app.api.routes) and GET /health.

route(), the lookups and the health probes are mocked: no database, no LLM.
"""

import logging

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import db
from app.api import routes as api
from app.controller import fallback, router
from app.llm import client as llm_client
from app.llm.base import LLMClient, LLMReply
from app.models.schemas import TranslationResult
from app.prompting import builder

client = TestClient(main.app)
BODY = {"text": "My mother will buy a blue umbrella.", "direction": "en_to_target", "lang": "yopowi"}
RESULT = TranslationResult(translated_text="Al kigch mba gelub akhu ngolt.", direction="en_to_target",
                           words_used=["al", "kigch"], rules_used=["VERB.FUTURE"], latency_ms=1234)


class FakeLLM:
    provider, model = "lmstudio", "some-model"

    def __init__(self, reachable=True):
        self.reachable = reachable

    def is_reachable(self):
        return self.reachable


class Calls(list):
    """The (request, llm) pairs route() got; .modes holds the mode of each call."""


@pytest.fixture
def api_calls(monkeypatch):
    """Mock the lang check, the LLM client and route(); returns the requests route() got."""
    requests = Calls()

    def fake_lang_name(lang):
        if lang != "yopowi":
            raise ValueError(f"Unknown language: {lang!r}")
        return "Yopowi"

    def fake_route(request, *, mode="rag", llm):
        requests.append((request, llm))
        modes.append(mode)
        return RESULT

    modes = []
    requests.modes = modes

    monkeypatch.setattr(api.dictionary_service, "get_lang_name", fake_lang_name)
    monkeypatch.setattr(api, "get_llm_client", FakeLLM)
    monkeypatch.setattr(api.pipeline, "route", fake_route)
    return requests


def _fallback(monkeypatch, code, reason):
    result = fallback.error_result("en_to_target", reason, code=code)
    monkeypatch.setattr(api.pipeline, "route", lambda request, *, mode="rag", llm: result)


def _detail(response):
    return response.json()["detail"]


# ---------------------------------------------------------------- /api/translate
def test_translate_success(api_calls) -> None:
    response = client.post("/api/translate", json=BODY)

    assert response.status_code == 200
    assert response.json() == RESULT.model_dump()
    [(request, llm)] = api_calls
    assert (request.source_text, request.source_lang, request.target_lang) == (BODY["text"], "en", "yopowi")
    assert isinstance(llm, FakeLLM)


@pytest.mark.parametrize("text", ["", "   "])
def test_empty_text_is_422(api_calls, text) -> None:
    response = client.post("/api/translate", json={**BODY, "text": text})

    assert response.status_code == 422
    assert _detail(response)[0]["loc"] == ["body", "text"]
    assert api_calls == []


def test_text_over_500_chars_is_422_and_500_is_ok(api_calls) -> None:
    assert client.post("/api/translate", json={**BODY, "text": "a" * 501}).status_code == 422
    assert client.post("/api/translate", json={**BODY, "text": "a" * 500}).status_code == 200


@pytest.mark.parametrize("missing", ["direction", "lang"])
def test_direction_and_lang_are_required(api_calls, missing) -> None:
    body = {k: v for k, v in BODY.items() if k != missing}

    assert client.post("/api/translate", json=body).status_code == 422


def test_unknown_lang_is_422(api_calls) -> None:
    response = client.post("/api/translate", json={**BODY, "lang": "klingon"})

    assert response.status_code == 422
    assert _detail(response) == [{"loc": ["body", "lang"], "msg": "Unknown language: 'klingon'",
                                  "type": "value_error"}]
    assert api_calls == []


def test_target_to_en_is_no_longer_422_and_maps_to_a_yopowi_source(api_calls) -> None:
    # SCRUM-130 replaces the old 422 (target_to_en "not available yet").
    response = client.post("/api/translate", json={**BODY, "text": "Kid mba chagakhku yald.",
                                                     "direction": "target_to_en"})

    assert response.status_code == 200
    request, _ = api_calls[0]
    assert (request.source_text, request.source_lang, request.target_lang) == ("Kid mba chagakhku yald.", "yopowi", "en")


def test_target_to_en_unknown_lang_is_still_422(api_calls) -> None:
    response = client.post("/api/translate", json={**BODY, "direction": "target_to_en", "lang": "klingon"})

    assert response.status_code == 422
    assert api_calls == []


def test_target_to_en_returns_a_translation_through_the_pipeline(monkeypatch) -> None:
    """The real route() with a fake LLM and no database (lookups and logging patched)."""
    class ReverseLLM(LLMClient):
        provider, model = "lmstudio", "fake"

        def generate(self, messages):
            assert messages[0].content.startswith("You translate from Yopowi")
            return LLMReply('{"translation": "I will drink water.", "unknown_words": ["chagakhku"], "notes": ""}',
                            "fake")

    class Conn:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def close(self):
            pass

    monkeypatch.setattr(api.dictionary_service, "get_lang_name", lambda lang: "Yopowi")
    monkeypatch.setattr(builder.dictionary_service, "get_lang_name", lambda lang: "Yopowi")
    monkeypatch.setattr(builder.grammar_service, "get_rules_by_kind", lambda kind, lang: [])
    monkeypatch.setattr(api, "get_llm_client", ReverseLLM)
    monkeypatch.setattr(api.pipeline, "gather_foreign", lambda text, lang, llm=None: ([], [], [], []))
    monkeypatch.setattr(api.pipeline.db, "connect", Conn)
    monkeypatch.setattr(api.pipeline.analytics_service, "log_translation", lambda conn, **row: 1)

    response = client.post("/api/translate", json={**BODY, "text": "Kid mba chagakhku yald.",
                                                     "direction": "target_to_en"})

    assert response.status_code == 200
    body = response.json()
    assert body["translated_text"] == "I will drink water."
    assert body["direction"] == "target_to_en" and not body["is_fallback"]


def test_mode_defaults_to_rag(api_calls) -> None:
    assert client.post("/api/translate", json=BODY).status_code == 200
    assert api_calls.modes == ["rag"]


@pytest.mark.parametrize("mode", ["rag", "full"])
def test_mode_is_passed_to_the_pipeline(api_calls, mode) -> None:
    assert client.post("/api/translate", json={**BODY, "mode": mode}).status_code == 200
    assert api_calls.modes == [mode]


def test_unknown_mode_is_422(api_calls) -> None:
    response = client.post("/api/translate", json={**BODY, "mode": "hybrid"})

    assert response.status_code == 422
    assert api_calls == []


def test_unknown_direction_is_422(api_calls) -> None:
    assert client.post("/api/translate", json={**BODY, "direction": "sideways"}).status_code == 422


def test_llm_down_is_503(api_calls, monkeypatch) -> None:
    _fallback(monkeypatch, "llm_unavailable", "LLM unavailable: lmstudio: APIConnectionError")
    response = client.post("/api/translate", json=BODY)

    assert response.status_code == 503
    assert response.json() == {"detail": "LLM server unreachable (lmstudio)"}


def test_retrieval_down_is_503(api_calls, monkeypatch) -> None:
    _fallback(monkeypatch, "retrieval_unavailable", "Retrieval unavailable: RuntimeError")
    response = client.post("/api/translate", json=BODY)

    assert response.status_code == 503
    assert response.json() == {"detail": "Retrieval unavailable: database or embedding server down"}


def test_database_down_during_lang_check_is_503(api_calls, monkeypatch) -> None:
    def down(lang):
        raise db.DatabaseUnavailable('connection to server at "db.private" failed')

    monkeypatch.setattr(api.dictionary_service, "get_lang_name", down)
    response = client.post("/api/translate", json=BODY)

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}


def test_missing_llm_setting_is_500_naming_the_setting(api_calls, monkeypatch) -> None:
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.setattr(api, "get_llm_client", llm_client.get_llm_client)
    response = client.post("/api/translate", json=BODY)

    assert response.status_code == 500
    assert response.json() == {"detail": "Configuration error: Set LLM_MODEL to the model to use (see .env.example)"}
    assert api_calls == []


def test_unknown_provider_is_500_without_echoing_the_value(api_calls, monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "secret-provider-name")
    monkeypatch.setenv("LLM_MODEL", "m")
    monkeypatch.setattr(api, "get_llm_client", llm_client.get_llm_client)
    response = client.post("/api/translate", json=BODY)

    assert response.status_code == 500
    assert "LLM_PROVIDER" in response.text and "secret-provider-name" not in response.text


def test_retrieval_config_error_is_500(api_calls, monkeypatch) -> None:
    _fallback(monkeypatch, "config_error", "Configuration error: SIMILARITY_THRESHOLD must be a number")
    response = client.post("/api/translate", json=BODY)

    assert response.status_code == 500
    assert response.json() == {"detail": "Configuration error: SIMILARITY_THRESHOLD must be a number"}


def test_bad_llm_reply_is_200_with_fallback(api_calls, monkeypatch) -> None:
    _fallback(monkeypatch, "llm_bad_reply", "LLM reply was not valid JSON after 2 attempts")
    response = client.post("/api/translate", json=BODY)

    assert response.status_code == 200
    assert response.json()["is_fallback"] is True
    assert response.json()["fallback_code"] == "llm_bad_reply"


SECRET_URL = "http://llm-secret-host.invalid:4321/v1"


def test_unreachable_llm_url_is_in_neither_response_nor_logs(monkeypatch, caplog) -> None:
    """A real client pointed at a recognizable unreachable URL, through the real route()."""
    monkeypatch.setenv("LLM_PROVIDER", "lmstudio")
    monkeypatch.setenv("LLM_BASE_URL", SECRET_URL)
    monkeypatch.setenv("LLM_API_KEY", "sk-secret-key-value")
    monkeypatch.setenv("LLM_MODEL", "some-model")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "2")
    monkeypatch.setattr(api.dictionary_service, "get_lang_name", lambda lang: "Yopowi")
    monkeypatch.setattr(builder.dictionary_service, "get_lang_name", lambda lang: "Yopowi")
    monkeypatch.setattr(builder.grammar_service, "get_rules_by_kind", lambda kind, lang: [])
    monkeypatch.setattr(router, "gather", lambda text, lang, llm=None: ([], [], [], []))

    def failing_log(conn, **row):
        raise ValueError("Unknown language: 'yopowi'")

    class Conn:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def close(self):
            pass

    monkeypatch.setattr(router.db, "connect", Conn)
    monkeypatch.setattr(router.analytics_service, "log_translation", failing_log)
    # Every logger at INFO, including openai/httpx. (At DEBUG, httpcore's own
    # connection trace names the host; DEBUG is never enabled for it here.)
    caplog.set_level(logging.INFO)

    response = client.post("/api/translate", json=BODY)

    assert response.status_code == 503
    assert response.json() == {"detail": "LLM server unreachable (lmstudio)"}
    for text in (response.text, caplog.text):
        assert "llm-secret-host" not in text and "sk-secret-key-value" not in text


# ---------------------------------------------------------------- /api/languages
def test_languages_lists_code_name_and_lexeme_count(monkeypatch) -> None:
    monkeypatch.setattr(api.dictionary_service, "get_languages", lambda: [("yopowi", "Yopowi", 3037)])
    response = client.get("/api/languages")

    assert response.status_code == 200
    assert response.json() == [{"code": "yopowi", "name": "Yopowi", "lexeme_count": 3037}]


def test_languages_database_down_is_503(monkeypatch) -> None:
    def down():
        raise db.DatabaseUnavailable("connection refused")

    monkeypatch.setattr(api.dictionary_service, "get_languages", down)
    response = client.get("/api/languages")

    assert response.status_code == 503 and response.json() == {"detail": "Database unavailable"}


# ---------------------------------------------------------------- /health
@pytest.mark.parametrize("postgres, llm, expected", [
    (True, FakeLLM(), {"status": "ok", "postgres": True, "llm": True,
                       "llm_provider": "lmstudio", "model": "some-model"}),
    (False, FakeLLM(), {"status": "degraded", "postgres": False, "llm": True,
                        "llm_provider": "lmstudio", "model": "some-model"}),
    (True, FakeLLM(reachable=False), {"status": "degraded", "postgres": True, "llm": False,
                                      "llm_provider": "lmstudio", "model": "some-model"}),
    (True, None, {"status": "degraded", "postgres": True, "llm": False,
                  "llm_provider": None, "model": None}),
])
def test_health_reports_each_dependency(monkeypatch, postgres, llm, expected) -> None:
    def get_client():
        if llm is None:
            raise ValueError("Set LLM_MODEL to the model to use (see .env.example)")
        return llm

    monkeypatch.setattr(main, "postgres_ok", lambda: postgres)
    monkeypatch.setattr(main, "get_llm_client", get_client)
    response = client.get("/health")

    assert response.status_code == 200  # setup.sh waits on /health; degraded is still alive
    assert response.json() == expected


def test_postgres_ok_runs_select_1(monkeypatch) -> None:
    queries = []
    monkeypatch.setattr(main.db, "fetch_all", lambda query: queries.append(query) or [(1,)])
    assert main.postgres_ok() is True and queries == ["SELECT 1"]

    def down(query):
        raise db.DatabaseUnavailable("connection refused")

    monkeypatch.setattr(main.db, "fetch_all", down)
    assert main.postgres_ok() is False


# ---------------------------------------------------------------- LLM probe
class FakeResponse:
    def __init__(self, ok, body=None):
        self.ok, self.body = ok, body

    def json(self):
        if self.body is None:
            raise ValueError("not JSON")
        return self.body


ANSWER = {"choices": [{"message": {"content": "OK"}}]}


@pytest.mark.parametrize("provider, key, headers, limit", [
    ("lmstudio", None, {}, "max_tokens"),
    ("lmstudio", "sk-real", {"Authorization": "Bearer sk-real"}, "max_tokens"),
    ("openai", "sk-real", {"Authorization": "Bearer sk-real"}, "max_completion_tokens"),
])
def test_is_reachable_makes_a_one_token_chat_call(monkeypatch, provider, key, headers, limit) -> None:
    calls = []
    monkeypatch.setattr(llm_client.requests, "post", lambda url, json, headers, timeout:
                        calls.append((url, json, headers, timeout)) or FakeResponse(True, ANSWER))
    llm = llm_client.OpenAICompatibleClient(provider, "http://localhost:1234/v1", "m", api_key=key)

    assert llm.is_reachable() is True
    [(url, body, sent_headers, timeout)] = calls
    assert url == "http://localhost:1234/v1/chat/completions" and sent_headers == headers and timeout == 5.0
    assert body["model"] == "m" and body[limit] == 1 and body["messages"][0]["role"] == "user"


@pytest.mark.parametrize("response", [
    FakeResponse(False, {"error": "No models loaded"}),   # e.g. LM Studio up, model unloaded
    FakeResponse(True, {"error": "model is loading"}),    # 200 without an answer
    FakeResponse(True, None),                             # 200, not JSON
    llm_client.requests.ConnectionError("refused"),       # server down (Nov 25)
    llm_client.requests.Timeout("slow"),                  # loading or busy past the timeout
])
def test_is_reachable_false_when_the_model_does_not_answer(monkeypatch, response) -> None:
    def post(url, json, headers, timeout):
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(llm_client.requests, "post", post)
    # A server that still lists its models must not count as up (what /health did on Nov 25).
    monkeypatch.setattr(llm_client.requests, "get", lambda *a, **k: FakeResponse(True, {"data": [{"id": "m"}]}))
    llm = llm_client.OpenAICompatibleClient("ollama", "http://localhost:11434/v1", "m")

    assert llm.is_reachable() is False


def test_gold_sentences_lists_the_25_gold_sentences_in_file_order() -> None:
    """SCRUM-154: GET /api/gold-sentences."""
    response = client.get("/api/gold-sentences")

    assert response.status_code == 200
    sentences = response.json()
    assert len(sentences) == 25
    assert all(set(s) == {"id", "en", "yo"} for s in sentences)
    assert sentences[0]["id"] == "gs-001"
    assert sentences[0]["en"] == "My mother will buy a blue umbrella at the market."


def test_gold_sentences_is_empty_when_the_file_is_missing(monkeypatch, tmp_path) -> None:
    from app.services import gold_reference
    monkeypatch.setattr(gold_reference, "GOLD_SET", tmp_path / "missing.json")
    response = client.get("/api/gold-sentences")

    assert response.status_code == 200 and response.json() == []
    assert gold_reference.list_sentences(path=tmp_path / "missing.json") == []


# ---------------------------------------------------------------- direction warnings
def _detects(monkeypatch, language, p_english=0.2):
    monkeypatch.setattr(api.language_detect, "detect",
                        lambda text, lang: {"language": language, "p_english": p_english, "words": []})


def test_warning_when_english_text_is_sent_as_target_to_en(api_calls, monkeypatch) -> None:
    _detects(monkeypatch, "english", 0.9)
    response = client.post("/api/translate", json={**BODY, "direction": "target_to_en"})

    assert response.status_code == 200
    assert len(response.json()["warnings"]) == 1 and "looks like English" in response.json()["warnings"][0]


def test_warning_when_yopowi_text_is_sent_as_en_to_target(api_calls, monkeypatch) -> None:
    _detects(monkeypatch, "yopowi", 0.1)

    assert "looks like Yopowi" in client.post("/api/translate", json=BODY).json()["warnings"][0]


def test_no_warning_when_the_text_matches_the_direction(api_calls, monkeypatch) -> None:
    _detects(monkeypatch, "english", 0.9)

    assert client.post("/api/translate", json=BODY).json()["warnings"] == []


def test_no_warning_without_a_classifier(api_calls, monkeypatch) -> None:
    def missing(text, lang):
        raise FileNotFoundError("no model")
    monkeypatch.setattr(api.language_detect, "detect", missing)

    assert client.post("/api/translate", json=BODY).json()["warnings"] == []


@pytest.mark.parametrize("answers, llm_up, status", [(True, True, "ok"), (False, False, "degraded")])
def test_health_llm_comes_from_a_real_chat_call(monkeypatch, answers, llm_up, status) -> None:
    """/health with the real client; only the HTTP call is faked. Down = the chat call fails even though
    GET /models still answers (LM Studio stopped mid-test on Nov 25 and /health still said llm: true)."""
    def post(url, json, headers, timeout):
        if not answers:
            raise llm_client.requests.ConnectionError("refused")
        return FakeResponse(True, ANSWER)

    monkeypatch.setattr(llm_client.requests, "post", post)
    monkeypatch.setattr(llm_client.requests, "get", lambda *a, **k: FakeResponse(True, {"data": [{"id": "m"}]}))
    monkeypatch.setattr(main, "get_llm_client",
                        lambda: llm_client.OpenAICompatibleClient("lmstudio", "http://localhost:1234/v1", "m"))
    monkeypatch.setattr(main, "postgres_ok", lambda: True)
    body = client.get("/health").json()

    assert body["llm"] is llm_up and body["status"] == status


def test_llm_rejected_is_500_with_the_likely_cause(api_calls, monkeypatch) -> None:
    """Nov 25: full mode at 8,192 context was refused by LM Studio and showed as "unreachable"."""
    _fallback(monkeypatch, "llm_rejected", "LLM rejected the request: lmstudio: OpenAIInvalidRequestError")
    response = client.post("/api/translate", json=BODY)

    assert response.status_code == 500
    assert response.json() == {"detail": "LLM rejected the request (lmstudio): the prompt may be longer than "
                                          "the model's loaded context window"}


def test_generate_raises_llm_rejected_on_http_400(monkeypatch) -> None:
    import httpx
    import openai

    from app.llm.base import LLMError, LLMRejected

    llm = llm_client.OpenAICompatibleClient("lmstudio", "http://localhost:1234/v1", "m")
    bad = openai.BadRequestError("context length exceeded", body=None,
                                 response=httpx.Response(400, request=httpx.Request("POST", "http://localhost")))
    down = openai.APIConnectionError(request=httpx.Request("POST", "http://localhost"))
    for error, expected in ((bad, LLMRejected), (down, LLMError)):
        def invoke(messages, error=error):
            raise error
        monkeypatch.setattr(llm, "_chat_model", type("M", (), {"invoke": staticmethod(invoke)})())
        with pytest.raises(LLMError) as caught:
            llm.generate([])
        assert type(caught.value) is expected
        assert "localhost" not in str(caught.value)  # never the URL
