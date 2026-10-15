"""Ollama native /api/chat client (not the OpenAI-compatible /v1).

Used by the gold-set evaluation, which needs settings /v1 does not expose: `think`, `keep_alive` and per-request
`options` (num_ctx, num_predict, seed). Every call is guarded and recorded:
  - before sending, the prompt is counted with tiktoken o200k_base; if prompt + num_predict > num_ctx the call is not
    sent (Ollama would silently drop the start of the prompt) and ContextOverflowError is raised (CONTEXT_OVERFLOW);
  - the answer is read from message.content only (message.thinking is the reasoning, never scored);
  - empty content with done_reason "length" raises ReasoningExhaustedError (REASONING_EXHAUSTED);
  - per-call stats go to `calls` (prompt_tokens, prompt_eval_count, eval_count, done_reason, thinking_len, ...).
"""

from typing import Callable

import requests
import tiktoken

from app.controller.translator import parse_response
from app.llm.base import LLMClient, LLMUnavailableError

ROLES = {"system": "system", "human": "user", "ai": "assistant"}
MESSAGE_OVERHEAD = 4   # role/separator tokens per message in gpt-oss's chat format
PROMPT_OVERHEAD = 64   # the chat template's own header text
_ENCODING = tiktoken.get_encoding("o200k_base")


class ContextOverflowError(RuntimeError):
    """The prompt plus the answer budget would not fit the context window, so the call was not sent."""


class ReasoningExhaustedError(RuntimeError):
    """The model used the whole answer budget on reasoning and returned no content."""


def _content(message) -> str:
    return message if isinstance(message, str) else message.content


def count_prompt_tokens(messages) -> int:
    if isinstance(messages, str):
        messages = [messages]
    return PROMPT_OVERHEAD + sum(len(_ENCODING.encode(_content(m))) + MESSAGE_OVERHEAD for m in messages)


def _requests_post(url: str, json: dict, timeout: float) -> dict:
    try:
        response = requests.post(url, json=json, timeout=timeout)
    except requests.RequestException as exc:
        raise LLMUnavailableError(f"Ollama is not reachable at {url}: {exc}") from exc
    if response.status_code != 200:
        raise LLMUnavailableError(f"Ollama returned HTTP {response.status_code}: {response.text[:300]}")
    return response.json()


class OllamaNativeClient(LLMClient):
    provider = "ollama"

    def __init__(self, config: dict, post: Callable[..., dict] = _requests_post):
        self.config = config
        self.model = config["model"]
        self.post = post
        self.calls: list[dict] = []
        self.last_usage: dict | None = None

    def _messages(self, prompt) -> list[dict]:
        if isinstance(prompt, str):
            return [{"role": "user", "content": prompt}]
        return [{"role": ROLES.get(m.type, "user"), "content": m.content} for m in prompt]

    def generate(self, prompt, **kwargs) -> str:
        options = self.config["options"]
        stats = {"prompt_tokens": count_prompt_tokens(prompt if not isinstance(prompt, str) else [prompt])}
        self.calls.append(stats)
        if stats["prompt_tokens"] + options["num_predict"] > options["num_ctx"]:
            stats["status"] = "CONTEXT_OVERFLOW"
            raise ContextOverflowError(f"CONTEXT_OVERFLOW: {stats['prompt_tokens']} prompt + {options['num_predict']} answer "
                                       f"tokens > num_ctx {options['num_ctx']}; not sent")
        body = {"model": self.model, "messages": self._messages(prompt), "think": self.config["think"],
                "keep_alive": self.config["keep_alive"], "options": options, "stream": False}
        try:
            data = self.post(f"{self.config['base_url']}/api/chat", json=body, timeout=self.config["timeout_s"])
        except LLMUnavailableError:
            stats["status"] = "ERROR"
            raise
        message = data.get("message") or {}
        content, thinking = message.get("content") or "", message.get("thinking") or ""
        stats.update(prompt_eval_count=data.get("prompt_eval_count"), eval_count=data.get("eval_count"),
                     done_reason=data.get("done_reason"), thinking_len=len(thinking), content_len=len(content),
                     prompt_eval_duration=data.get("prompt_eval_duration"), total_duration=data.get("total_duration"))
        self.last_usage = {"input_tokens": data.get("prompt_eval_count") or 0, "output_tokens": data.get("eval_count") or 0}
        if not content.strip() and data.get("done_reason") == "length":
            stats.update(parse_ok=False, status="REASONING_EXHAUSTED")
            raise ReasoningExhaustedError(f"REASONING_EXHAUSTED: no content after {data.get('eval_count')} tokens "
                                          f"(thinking {len(thinking)} chars, num_predict {options['num_predict']})")
        try:
            parse_response(content)
            stats["parse_ok"] = True
        except ValueError:
            stats["parse_ok"] = False
        stats["status"] = "OK"
        return content

    def embed(self, text: str) -> list[float]:
        raise NotImplementedError("the native client is for chat only; embeddings use app.llm.embeddings")
