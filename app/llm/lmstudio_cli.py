"""
LM Studio connection tester + interactive prompt.

Reads LMSTUDIO_BASE_URL, LMSTUDIO_API_KEY and LMSTUDIO_MODEL from .env and
talks to LM Studio's OpenAI-compatible API directly (requests only), so it
works even while the app's LLM adapter is still a stub.

Usage (from the repo root, venv active):
    python -m app.llm.lmstudio_cli                 # check connection, then chat
    python -m app.llm.lmstudio_cli --check         # connection check only
    python -m app.llm.lmstudio_cli --once "Say pong"
    python -m app.llm.lmstudio_cli --url http://my-lmstudio-host.local:1234/v1

Interactive commands:
    :models          list models the server has
    :model <id>      switch model
    :system <text>   set a system prompt (":system" alone clears it)
    :effort <low|medium|high|off>   reasoning effort for reasoning models
    :quit            exit (Ctrl-D / Ctrl-C also work)

Exit codes for --check / --once: 0 ok, 1 auth rejected, 2 unreachable,
3 model not available, 4 other HTTP/API error.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from dataclasses import dataclass, field

import requests

DEFAULT_BASE_URL = "http://localhost:1234/v1"
PLACEHOLDER_KEY = "<INPUT API KEY HERE>"
ENDPOINT_SUFFIXES = ("/chat/completions", "/completions", "/models", "/embeddings")


# ---------------------------------------------------------------- errors
class LMStudioError(Exception):
    exit_code = 4


class AuthError(LMStudioError):
    exit_code = 1


class UnreachableError(LMStudioError):
    exit_code = 2


class ModelNotFoundError(LMStudioError):
    exit_code = 3


# ---------------------------------------------------------------- config
def normalize_base_url(url: str) -> str:
    """Accept either the base URL (.../v1) or a full endpoint URL.

    "https://host/v1/chat/completions" -> "https://host/v1"
    "http://host:1234/v1/"             -> "http://host:1234/v1"
    """
    url = (url or "").strip().rstrip("/")
    for suffix in ENDPOINT_SUFFIXES:
        if url.endswith(suffix):
            url = url[: -len(suffix)]
            break
    return url.rstrip("/")


@dataclass
class Config:
    base_url: str
    api_key: str | None
    model: str | None
    timeout: float = 120.0
    reasoning_effort: str | None = None

    @classmethod
    def from_env(cls, url=None, key=None, model=None, timeout=None, effort=None) -> "Config":
        api_key = key if key is not None else os.environ.get("LMSTUDIO_API_KEY")
        if api_key in ("", PLACEHOLDER_KEY):
            api_key = None
        model = model or os.environ.get("LMSTUDIO_MODEL") or None
        if model == "local-model":  # .env.example placeholder
            model = None
        return cls(
            base_url=normalize_base_url(url or os.environ.get("LMSTUDIO_BASE_URL") or DEFAULT_BASE_URL),
            api_key=api_key,
            model=model,
            timeout=float(timeout or os.environ.get("LLM_TIMEOUT_SECONDS", "120")),
            reasoning_effort=effort or os.environ.get("LMSTUDIO_REASONING_EFFORT") or None,
        )


# ---------------------------------------------------------------- client
@dataclass
class ChatResult:
    text: str
    model: str
    seconds: float
    usage: dict = field(default_factory=dict)
    raw_content: str = ""


def extract_final_answer(content: str) -> str:
    """Strip reasoning traces some local models put in the content field."""
    content = content or ""
    marker = "<|channel|>final<|message|>"
    if marker in content:
        content = content.rsplit(marker, 1)[1]
        content = content.split("<|return|>")[0].split("<|end|>")[0]
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL)
    return content.strip()


class LMStudioClient:
    def __init__(self, config: Config, session: requests.Session | None = None):
        self.config = config
        self.session = session or requests.Session()

    def _headers(self) -> dict:
        h = {"Content-Type": "application/json"}
        if self.config.api_key:
            h["Authorization"] = f"Bearer {self.config.api_key}"
        return h

    def _request(self, method: str, path: str, **kw) -> dict:
        url = f"{self.config.base_url}{path}"
        try:
            r = self.session.request(method, url, headers=self._headers(), timeout=self.config.timeout, **kw)
        except requests.exceptions.SSLError as exc:
            raise UnreachableError(f"TLS error talking to {url}: {exc}") from exc
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as exc:
            raise UnreachableError(
                f"Can't reach LM Studio at {self.config.base_url} ({exc.__class__.__name__}).\n"
                "  - Is LM Studio's server running on the Mac mini?\n"
                "  - Remote URL (*.ts.net, Funnel): is Funnel enabled on the Mac mini?\n"
                "  - Local URL (*.local): are you on the same network?"
            ) from exc
        if r.status_code in (401, 403):
            hint = "no API key is set (LMSTUDIO_API_KEY)" if not self.config.api_key else "the API key was rejected"
            raise AuthError(f"HTTP {r.status_code} from {url}: {hint}. {_error_message(r)}")
        if r.status_code == 404 and path == "/chat/completions":
            raise ModelNotFoundError(f"HTTP 404: model {self.config.model!r} not available. {_error_message(r)}")
        if r.status_code >= 400:
            raise LMStudioError(f"HTTP {r.status_code} from {url}: {_error_message(r)}")
        try:
            return r.json()
        except ValueError as exc:
            raise LMStudioError(f"Non-JSON response from {url}: {r.text[:200]!r}") from exc

    def list_models(self) -> list[str]:
        data = self._request("GET", "/models")
        return [m.get("id", "?") for m in data.get("data", [])]

    def chat(self, prompt: str, system: str | None = None, model: str | None = None) -> ChatResult:
        model = model or self.config.model
        if not model:
            raise ModelNotFoundError("No model set. Use --model, LMSTUDIO_MODEL in .env, or :model <id>.")
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        body = {"model": model, "messages": messages}
        if self.config.reasoning_effort:
            body["reasoning_effort"] = self.config.reasoning_effort
        start = time.perf_counter()
        data = self._request("POST", "/chat/completions", json=body)
        seconds = time.perf_counter() - start
        try:
            content = data["choices"][0]["message"].get("content") or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise LMStudioError(f"Unexpected response shape: {str(data)[:300]}") from exc
        return ChatResult(extract_final_answer(content), data.get("model", model), seconds,
                          data.get("usage") or {}, content)


def _error_message(r: requests.Response) -> str:
    try:
        err = r.json().get("error")
        return err.get("message", str(err)) if isinstance(err, dict) else str(err or r.text[:200])
    except ValueError:
        return r.text[:200]


# ---------------------------------------------------------------- CLI
def check(client: LMStudioClient, out=print) -> list[str]:
    """Connection + auth check. Returns model ids; raises LMStudioError on failure."""
    cfg = client.config
    out(f"LM Studio: {cfg.base_url}")
    out(f"API key:   {'set (' + cfg.api_key[:6] + '…)' if cfg.api_key else 'not set'}")
    start = time.perf_counter()
    models = client.list_models()
    out(f"Connected in {time.perf_counter() - start:.2f}s; {len(models)} model(s) available:")
    for m in models:
        out(f"  {'*' if m == cfg.model else ' '} {m}")
    if cfg.model and cfg.model not in models:
        raise ModelNotFoundError(f"LMSTUDIO_MODEL={cfg.model!r} is not in the server's model list above.")
    if not cfg.model and models:
        cfg.model = next((m for m in models if "embed" not in m.lower()), models[0])
        out(f"No model configured; using {cfg.model}")
    return models


def print_result(res: ChatResult, out=print) -> None:
    out(res.text if res.text else "(empty answer - the model may have spent its output on reasoning)")
    u = res.usage
    toks = f", {u.get('prompt_tokens', '?')} in / {u.get('completion_tokens', '?')} out tokens" if u else ""
    out(f"[{res.model}, {res.seconds:.2f}s{toks}]")


def repl(client: LMStudioClient, input_fn=input, out=print) -> None:
    system = None
    out("Type a prompt and press Enter. :models  :model <id>  :system <text>  :effort <level|off>  :quit")
    while True:
        try:
            line = input_fn(f"{client.config.model}> ").strip()
        except (EOFError, KeyboardInterrupt):
            out("")
            return
        if not line:
            continue
        if line in (":q", ":quit", ":exit"):
            return
        try:
            if line == ":models":
                for m in client.list_models():
                    out(f"  {'*' if m == client.config.model else ' '} {m}")
            elif line.startswith(":model "):
                client.config.model = line.split(None, 1)[1].strip()
                out(f"model = {client.config.model}")
            elif line.startswith(":system"):
                system = line[len(":system"):].strip() or None
                out(f"system prompt = {system!r}")
            elif line.startswith(":effort"):
                level = line[len(":effort"):].strip().lower()
                client.config.reasoning_effort = None if level in ("", "off", "none") else level
                out(f"reasoning_effort = {client.config.reasoning_effort}")
            elif line.startswith(":"):
                out("Unknown command.")
            else:
                print_result(client.chat(line, system=system), out)
        except LMStudioError as exc:
            out(f"ERROR: {exc}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Test the LM Studio connection and send prompts interactively.")
    p.add_argument("--url", help="base URL (…/v1) or full endpoint URL; overrides LMSTUDIO_BASE_URL")
    p.add_argument("--key", help="API key; overrides LMSTUDIO_API_KEY")
    p.add_argument("--model", help="model id; overrides LMSTUDIO_MODEL")
    p.add_argument("--effort", help="reasoning_effort for reasoning models (low|medium|high)")
    p.add_argument("--timeout", type=float, help="seconds per request (default 120)")
    p.add_argument("--check", action="store_true", help="only check the connection, then exit")
    p.add_argument("--once", metavar="PROMPT", help="send one prompt, print the answer, exit")
    p.add_argument("--no-dotenv", action="store_true", help="don't read .env")
    args = p.parse_args(argv)

    if not args.no_dotenv:
        try:
            from dotenv import load_dotenv
            load_dotenv()
        except ImportError:
            pass

    client = LMStudioClient(Config.from_env(args.url, args.key, args.model, args.timeout, args.effort))
    try:
        check(client)
        if args.check:
            print("OK")
            return 0
        if args.once is not None:
            print_result(client.chat(args.once))
            return 0
    except LMStudioError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return exc.exit_code
    repl(client)
    return 0


if __name__ == "__main__":
    sys.exit(main())
