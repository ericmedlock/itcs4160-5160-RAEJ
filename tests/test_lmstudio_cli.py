"""Test harness for app/llm/lmstudio_cli.py.

Unit tests run a tiny fake LM Studio server on localhost (real HTTP, no
mocking library), so they need no LM Studio and no network.

The live test talks to the real server from .env. It is skipped unless
RAEJ_LIVE_LMSTUDIO=1:
    RAEJ_LIVE_LMSTUDIO=1 pytest tests/test_lmstudio_cli.py -k live -s
"""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.llm import lmstudio_cli as cli

GOOD_KEY = "sk-lm-test:secret"


class FakeLMStudio(BaseHTTPRequestHandler):
    models = ["openai/gpt-oss-20b", "text-embedding-nomic-embed-text-v1.5"]
    reply = "pong"
    seen: list = []

    def log_message(self, *a):  # keep pytest output clean
        pass

    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _authorized(self):
        if self.headers.get("Authorization") != f"Bearer {GOOD_KEY}":
            self._send(401, {"error": {"message": "Invalid API key"}})
            return False
        return True

    def do_GET(self):
        FakeLMStudio.seen.append(("GET", self.path, dict(self.headers), None))
        if not self._authorized():
            return
        if self.path == "/v1/models":
            self._send(200, {"data": [{"id": m} for m in self.models]})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeLMStudio.seen.append(("POST", self.path, dict(self.headers), body))
        if not self._authorized():
            return
        if self.path != "/v1/chat/completions":
            return self._send(404, {"error": "not found"})
        if body["model"] not in self.models:
            return self._send(404, {"error": {"message": f"model {body['model']} not found"}})
        self._send(200, {"model": body["model"],
                         "choices": [{"message": {"role": "assistant", "content": self.reply}}],
                         "usage": {"prompt_tokens": 12, "completion_tokens": 3}})


@pytest.fixture
def server():
    FakeLMStudio.seen = []
    FakeLMStudio.reply = "pong"
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), FakeLMStudio)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/v1"
    httpd.shutdown()


def client_for(url, key=GOOD_KEY, model="openai/gpt-oss-20b"):
    return cli.LMStudioClient(cli.Config(base_url=cli.normalize_base_url(url), api_key=key, model=model, timeout=5))


# ---------------------------------------------------------------- config
@pytest.mark.parametrize("given, expected", [
    ("https://erics-mac-mini.tail189dc1.ts.net/v1/chat/completions", "https://erics-mac-mini.tail189dc1.ts.net/v1"),
    ("https://erics-mac-mini.tail189dc1.ts.net/v1", "https://erics-mac-mini.tail189dc1.ts.net/v1"),
    ("http://Erics-M4-mini.local:1234/v1/", "http://Erics-M4-mini.local:1234/v1"),
    ("http://localhost:1234/v1/models", "http://localhost:1234/v1"),
])
@pytest.mark.unit
def test_normalize_base_url(given, expected):
    assert cli.normalize_base_url(given) == expected


@pytest.mark.unit
def test_config_ignores_placeholders(monkeypatch):
    monkeypatch.setenv("LMSTUDIO_BASE_URL", "https://x.ts.net/v1/chat/completions")
    monkeypatch.setenv("LMSTUDIO_API_KEY", "<INPUT API KEY HERE>")
    monkeypatch.setenv("LMSTUDIO_MODEL", "local-model")
    cfg = cli.Config.from_env()
    assert cfg.base_url == "https://x.ts.net/v1"
    assert cfg.api_key is None
    assert cfg.model is None


@pytest.mark.unit
def test_cli_flags_override_env(monkeypatch):
    monkeypatch.setenv("LMSTUDIO_BASE_URL", "https://remote/v1")
    monkeypatch.setenv("LMSTUDIO_API_KEY", "env-key")
    cfg = cli.Config.from_env(url="http://local:1234/v1", key="flag-key", model="m")
    assert (cfg.base_url, cfg.api_key, cfg.model) == ("http://local:1234/v1", "flag-key", "m")


@pytest.mark.parametrize("raw, expected", [
    ("pong", "pong"),
    ("<think>reasoning</think>\npong", "pong"),
    ("<|channel|>analysis<|message|>hmm<|end|><|start|>assistant<|channel|>final<|message|>pong<|return|>", "pong"),
])
@pytest.mark.unit
def test_extract_final_answer(raw, expected):
    assert cli.extract_final_answer(raw) == expected


# ---------------------------------------------------------------- HTTP
@pytest.mark.unit
def test_check_lists_models_and_sends_bearer_key(server):
    lines = []
    models = cli.check(client_for(server), out=lines.append)
    assert "openai/gpt-oss-20b" in models
    method, path, headers, _ = FakeLMStudio.seen[0]
    assert (method, path) == ("GET", "/v1/models")
    assert headers["Authorization"] == f"Bearer {GOOD_KEY}"
    assert not any(GOOD_KEY in line for line in lines), "full key must never be printed"


@pytest.mark.unit
def test_full_endpoint_url_in_env_still_works(server):
    cli.check(client_for(server + "/chat/completions"), out=lambda *_: None)
    assert FakeLMStudio.seen[0][1] == "/v1/models"


@pytest.mark.unit
def test_wrong_key_raises_auth_error(server):
    with pytest.raises(cli.AuthError, match="rejected"):
        client_for(server, key="wrong").list_models()


@pytest.mark.unit
def test_missing_key_says_so(server):
    with pytest.raises(cli.AuthError, match="no API key"):
        client_for(server, key=None).list_models()


@pytest.mark.unit
def test_unreachable_server():
    c = cli.LMStudioClient(cli.Config("http://127.0.0.1:9/v1", GOOD_KEY, "m", timeout=2))
    with pytest.raises(cli.UnreachableError, match="Funnel"):
        c.list_models()


@pytest.mark.unit
def test_configured_model_missing_from_server(server):
    with pytest.raises(cli.ModelNotFoundError):
        cli.check(client_for(server, model="not-loaded"), out=lambda *_: None)


@pytest.mark.unit
def test_no_model_configured_picks_first_chat_model(server):
    c = client_for(server, model=None)
    cli.check(c, out=lambda *_: None)
    assert c.config.model == "openai/gpt-oss-20b"


@pytest.mark.unit
def test_chat_sends_messages_and_returns_answer(server):
    FakeLMStudio.reply = "<think>x</think>pong"
    res = client_for(server).chat("Say pong", system="Be terse")
    assert res.text == "pong"
    assert res.usage["completion_tokens"] == 3
    body = FakeLMStudio.seen[-1][3]
    assert body["messages"] == [{"role": "system", "content": "Be terse"}, {"role": "user", "content": "Say pong"}]
    assert "reasoning_effort" not in body


@pytest.mark.unit
def test_reasoning_effort_sent_when_set(server):
    c = client_for(server)
    c.config.reasoning_effort = "low"
    c.chat("hi")
    assert FakeLMStudio.seen[-1][3]["reasoning_effort"] == "low"


@pytest.mark.unit
def test_repl_runs_commands_and_prompts(server):
    inputs = iter([":models", ":system be brief", "Say pong", ":model not-loaded", "hi", ":quit"])
    out = []
    cli.repl(client_for(server), input_fn=lambda _p: next(inputs), out=out.append)
    text = "\n".join(out)
    assert "openai/gpt-oss-20b" in text
    assert "pong" in text
    assert "ERROR:" in text  # bad model reported, loop keeps going


@pytest.mark.unit
def test_main_exit_codes(server, monkeypatch, capsys):
    for var in ("LMSTUDIO_BASE_URL", "LMSTUDIO_API_KEY", "LMSTUDIO_MODEL"):
        monkeypatch.delenv(var, raising=False)
    base = ["--no-dotenv", "--url", server, "--model", "openai/gpt-oss-20b"]
    assert cli.main(base + ["--key", GOOD_KEY, "--check"]) == 0
    assert cli.main(base + ["--key", GOOD_KEY, "--once", "Say pong"]) == 0
    assert "pong" in capsys.readouterr().out
    assert cli.main(base + ["--key", "wrong", "--check"]) == 1
    assert cli.main(["--no-dotenv", "--url", "http://127.0.0.1:9/v1", "--key", GOOD_KEY, "--timeout", "2", "--check"]) == 2


# ---------------------------------------------------------------- live
@pytest.mark.skipif(os.environ.get("RAEJ_LIVE_LMSTUDIO") != "1", reason="set RAEJ_LIVE_LMSTUDIO=1 to call the real LM Studio")
@pytest.mark.live
def test_live_lmstudio():
    from dotenv import load_dotenv

    load_dotenv()
    client = cli.LMStudioClient(cli.Config.from_env())
    models = cli.check(client)
    assert models, "server returned no models"
    res = client.chat("Reply with only the word: pong")
    print(f"\nlive answer: {res.text!r} in {res.seconds:.2f}s")
    assert "pong" in res.text.lower()
