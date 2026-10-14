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
    with pytest.raises(ValueError, match="klingon"):
        get_llm_client("klingon")


@pytest.mark.unit
def test_get_llm_client_ollama_from_env(monkeypatch):
    from app.llm.client import get_llm_client
    from app.llm.ollama_adapter import OllamaAdapter

    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama.test:11434/v1")
    monkeypatch.setenv("OLLAMA_MODEL", "gpt-oss:20b")
    client = get_llm_client()
    assert isinstance(client, OllamaAdapter)
    assert (client.provider, client.model, client.base_url) == ("ollama", "gpt-oss:20b", "http://ollama.test:11434/v1")


@pytest.mark.unit
@pytest.mark.parametrize("fixture", ["ollama_chat_gptoss_low.json", "ollama_chat_gptoss_default.json"])
def test_ollama_generate_returns_only_the_final_answer_from_recorded_responses(fixture):
    """Recorded from Ollama 0.34 /v1/chat/completions with gpt-oss:20b: the reasoning is a separate `reasoning` field."""
    from app.llm.ollama_adapter import OllamaAdapter

    body = json.loads((FIXTURES / fixture).read_text())
    assert body["choices"][0]["message"]["reasoning"]
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=body)

    adapter = OllamaAdapter(base_url="http://ollama.test:11434/v1", model="gpt-oss:20b",
                            http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert adapter.generate("Reply with only the word: pong") == "pong"
    sent = json.loads(seen[0].content)
    assert seen[0].url.path == "/v1/chat/completions"
    assert sent["model"] == "gpt-oss:20b" and sent["reasoning_effort"] == "low"
    assert seen[0].headers["authorization"] == "Bearer ollama"


@pytest.mark.unit
def test_ollama_down_error_names_ollama():
    from app.llm.ollama_adapter import OllamaAdapter

    def handler(request):
        raise httpx.ConnectError("connection refused")

    adapter = OllamaAdapter(base_url="http://ollama.test:11434/v1", model="gpt-oss:20b", max_retries=0,
                            http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(LLMUnavailableError, match="Ollama is not reachable at http://ollama.test:11434/v1"):
        adapter.generate("hi")


@pytest.mark.unit
def test_ollama_embedder_from_env(monkeypatch):
    from app.llm.embeddings import get_embedder

    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama.test:11434/v1")
    monkeypatch.delenv("OLLAMA_EMBED_MODEL", raising=False)
    embedder = get_embedder("ollama")
    assert embedder.model == "nomic-embed-text"
    assert embedder._client.openai_api_base == "http://ollama.test:11434/v1"
    # Ollama rejects token-id input exactly like LM Studio (400 'invalid input type'), so the length check is off.
    assert embedder._client.check_embedding_ctx_length is False


@pytest.mark.unit
def test_unknown_embedding_provider():
    from app.llm.embeddings import get_embedder

    with pytest.raises(ValueError, match="klingon"):
        get_embedder("klingon")


def _models_endpoint(monkeypatch, ids, seen):
    from app import state

    def fake_get(url, headers=None, timeout=None):
        seen.append((url, headers or {}))
        return httpx.Response(200, json={"data": [{"id": i} for i in ids]}, request=httpx.Request("GET", url))

    monkeypatch.setattr(state.httpx, "get", fake_get)
    return state


@pytest.mark.unit
def test_llm_health_check_ollama(monkeypatch):
    seen = []
    state = _models_endpoint(monkeypatch, ["gpt-oss:20b", "nomic-embed-text:latest"], seen)
    llm = type("L", (), {"provider": "ollama", "model": "gpt-oss:20b", "base_url": "http://ollama.test:11434/v1"})()
    result = state.llm_check(llm)()
    assert result["ok"] is True and result["provider"] == "ollama"
    assert seen[0][0] == "http://ollama.test:11434/v1/models"
    missing = type("L", (), {"provider": "ollama", "model": "qwen3:8b", "base_url": "http://ollama.test:11434/v1"})()
    assert state.llm_check(missing)()["ok"] is False


@pytest.mark.unit
def test_embedding_health_check_is_provider_aware(monkeypatch):
    seen = []
    state = _models_endpoint(monkeypatch, ["gpt-oss:20b", "nomic-embed-text:latest"], seen)
    embedder = type("E", (), {"provider": "ollama", "model": "nomic-embed-text", "base_url": "http://ollama.test:11434/v1"})()
    vector = type("V", (), {"count": lambda self: 4402})()
    result = state.embeddings_check(embedder, vector)()
    assert result == {"ok": True, "provider": "ollama", "model": "nomic-embed-text", "url": "http://ollama.test:11434/v1",
                      "count": 4402, "detail": "reachable"}
    empty = type("V", (), {"count": lambda self: 0})()
    assert state.embeddings_check(embedder, empty)()["ok"] is False
    gone = type("E", (), {"provider": "ollama", "model": "mxbai-embed-large", "base_url": "http://ollama.test:11434/v1"})()
    assert state.embeddings_check(gone, vector)()["ok"] is False


@pytest.mark.live
def test_live_ollama_generate_and_embed():
    """Real Ollama (OLLAMA_BASE_URL, default host.docker.internal from compose) with OLLAMA_MODEL + OLLAMA_EMBED_MODEL."""
    from app.llm.embeddings import get_embedder
    from app.llm.ollama_adapter import OllamaAdapter

    adapter = OllamaAdapter()
    answer = adapter.generate("Reply with only the word: pong")
    assert answer.strip().lower().strip(".") == "pong"
    assert len(get_embedder("ollama").embed_documents(["eat"])[0]) == 768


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
