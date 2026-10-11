"""Phase 3: LLM adapters and final-answer extraction (gpt-oss is a reasoning model)."""

import json
from pathlib import Path

import httpx
import pytest

from app.llm.base import LLMUnavailableError
from app.llm.lmstudio_adapter import LMStudioAdapter
from app.llm.reasoning import extract_final_answer

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.mark.unit
@pytest.mark.parametrize(
    "raw, expected",
    [
        ("pong", "pong"),
        ("  pong \n", "pong"),
        ("<think>User wants pong.</think>pong", "pong"),
        ("<think>\nmulti\nline\n</think>\n\n{\"translation\": \"kid khipkhe\"}", "{\"translation\": \"kid khipkhe\"}"),
        ("<|channel|>analysis<|message|>Need pong.<|end|><|start|>assistant<|channel|>final<|message|>pong<|return|>", "pong"),
        ("analysis text<|channel|>final<|message|>pong", "pong"),
    ],
)
def test_extract_final_answer(raw, expected):
    assert extract_final_answer(raw) == expected


def _adapter_with_recorded(response_file: str, seen: list):
    body = json.loads((FIXTURES / response_file).read_text())

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=body)

    return LMStudioAdapter(base_url="http://lmstudio.test/v1", model="openai/gpt-oss-20b", http_client=httpx.Client(transport=httpx.MockTransport(handler)))


@pytest.mark.unit
@pytest.mark.parametrize("fixture", ["lmstudio_chat_p6.json", "lmstudio_chat_p6_low_effort.json"])
def test_generate_returns_only_the_final_answer_from_recorded_responses(fixture):
    seen = []
    adapter = _adapter_with_recorded(fixture, seen)
    assert adapter.generate("Reply with only the word: pong") == "pong"
    request = seen[0]
    assert request.url.path == "/v1/chat/completions"
    sent = json.loads(request.content)
    assert sent["model"] == "openai/gpt-oss-20b"
    assert sent["reasoning_effort"] == "low"


@pytest.mark.unit
def test_generate_raises_clear_error_when_server_is_down():
    def handler(request):
        raise httpx.ConnectError("connection refused")

    adapter = LMStudioAdapter(base_url="http://lmstudio.test/v1", model="m", max_retries=0, http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(LLMUnavailableError, match="LM Studio"):
        adapter.generate("hi")


@pytest.mark.unit
def test_get_llm_client_defaults_to_lmstudio(monkeypatch):
    from app.llm.client import get_llm_client

    monkeypatch.setenv("LLM_PROVIDER", "lmstudio")
    monkeypatch.setenv("LMSTUDIO_MODEL", "openai/gpt-oss-20b")
    client = get_llm_client()
    assert isinstance(client, LMStudioAdapter)
    assert client.model == "openai/gpt-oss-20b"
    with pytest.raises(ValueError):
        get_llm_client("ollama")


@pytest.mark.live
def test_live_generate_and_embed():
    adapter = LMStudioAdapter()
    answer = adapter.generate("Reply with only the word: pong")
    assert answer.strip().lower().strip(".") == "pong"
    assert len(adapter.embed("eat")) == 768


@pytest.mark.unit
@pytest.mark.parametrize("env_key, expected", [("secret-123", "Bearer secret-123"), (None, "Bearer lm-studio")])
def test_lmstudio_adapter_sends_api_key_from_env(monkeypatch, env_key, expected):
    if env_key:
        monkeypatch.setenv("LMSTUDIO_API_KEY", env_key)
    else:
        monkeypatch.delenv("LMSTUDIO_API_KEY", raising=False)
    seen = []
    _adapter_with_recorded("lmstudio_chat_p6.json", seen).generate("ping")
    assert seen[0].headers["authorization"] == expected


@pytest.mark.unit
def test_lmstudio_embedder_uses_api_key_from_env(monkeypatch):
    from app.llm.embeddings import get_embedder

    monkeypatch.setenv("LMSTUDIO_API_KEY", "secret-123")
    embedder = get_embedder("lmstudio")
    assert embedder._client.openai_api_key.get_secret_value() == "secret-123"


@pytest.mark.unit
def test_llm_health_check_sends_api_key(monkeypatch):
    from app import state

    monkeypatch.setenv("LMSTUDIO_API_KEY", "secret-123")
    seen = {}

    def fake_get(url, headers=None, timeout=None):
        seen["headers"] = headers or {}
        return httpx.Response(200, json={"data": [{"id": "m"}]}, request=httpx.Request("GET", url))

    monkeypatch.setattr(state.httpx, "get", fake_get)
    llm = type("L", (), {"provider": "lmstudio", "model": "m", "base_url": "http://lmstudio.test/v1"})()
    assert state.llm_check(llm)()["ok"] is True
    assert seen["headers"]["Authorization"] == "Bearer secret-123"
