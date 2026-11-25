"""
LLM client factory.

One OpenAI-compatible chat client for every provider. LM Studio, Ollama
and the OpenAI API all speak the same HTTP API, so the providers differ
only in their default base URL and whether they need a key:

    LLM_PROVIDER   lmstudio | ollama | openai   (default lmstudio)
    LLM_BASE_URL   overrides the provider default below
    LLM_API_KEY    optional for lmstudio and ollama, required for openai
    LLM_MODEL      required; there is no built-in model name
    LLM_TIMEOUT_SECONDS   per request, default 120
    LLM_TEMPERATURE       optional; unset = the server's default (some OpenAI
                          reasoning models reject a temperature)
    LLM_SEED              sampling seed sent with every request, default 42
                          (same prompt + temperature 0 + seed = same reply, on
                          servers that honour it; Ollama's /v1 API takes `seed`
                          and `temperature` as top-level fields, no `options`)

get_llm_client() is the single entry point; never build a chat model or
call a provider SDK directly from elsewhere.
"""

import os

import openai
import requests
from langchain_core.messages import BaseMessage
from langchain_openai import ChatOpenAI

from app.llm.base import LLMClient, LLMError, LLMRejected, LLMReply
from app.llm.lmstudio_cli import extract_final_answer

DEFAULT_BASE_URLS = {
    "lmstudio": "http://localhost:1234/v1",
    "ollama": "http://localhost:11434/v1",
    "openai": "https://api.openai.com/v1",
}

# The OpenAI client always sends a key; local servers ignore it.
LOCAL_PLACEHOLDER_KEY = "not-needed"
DEFAULT_SEED = 42


class OpenAICompatibleClient(LLMClient):
    """LLMClient for any OpenAI-compatible server, via langchain_openai.ChatOpenAI."""

    def __init__(self, provider: str, base_url: str, model: str,
                 api_key: str | None = None, timeout: float = 120.0,
                 temperature: float | None = None, seed: int | None = None) -> None:
        self.provider = provider
        self.base_url = base_url
        self.model = model
        self.temperature = temperature
        self.seed = seed
        self._api_key = api_key
        self._chat_model = ChatOpenAI(
            model=model,
            base_url=base_url,
            api_key=api_key or LOCAL_PLACEHOLDER_KEY,
            timeout=timeout,
            max_retries=0,  # the translator decides about retries
            # Unset: send no temperature and let the server use its default.
            **({} if temperature is None else {"temperature": temperature}),
            **({} if seed is None else {"seed": seed}),
        )

    def is_reachable(self, timeout: float = 5.0) -> bool:
        """True if the model answers a real one-token chat completion within `timeout` seconds (Bearer key
        only if one is set). GET /models is not enough: a server can list models while chat calls fail.
        False when the server is down, the model is not loaded (or still loading), or it is busy longer
        than `timeout` with another request."""
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        # OpenAI's newer models reject max_tokens; the local servers take it.
        limit = "max_completion_tokens" if self.provider == "openai" else "max_tokens"
        body = {"model": self.model, "messages": [{"role": "user", "content": "Reply with OK."}], limit: 1}
        try:
            response = requests.post(f"{self.base_url}/chat/completions", json=body, headers=headers,
                                     timeout=timeout)
            return response.ok and bool(response.json().get("choices"))
        except (requests.RequestException, ValueError):
            return False

    def generate(self, messages: list[BaseMessage]) -> LLMReply:
        try:
            response = self._chat_model.invoke(messages)
        except openai.BadRequestError as exc:  # the server refused it, e.g. prompt over the context window
            raise LLMRejected(f"{self.provider}: {type(exc).__name__}") from None
        except openai.OpenAIError as exc:
            # Provider and error type only: the base URL (e.g. the team's
            # Funnel URL) and the key never go into messages or logs.
            raise LLMError(f"{self.provider}: {type(exc).__name__}") from None
        usage = response.usage_metadata or {}
        return LLMReply(
            text=extract_final_answer(response.content),
            model=response.response_metadata.get("model_name") or self.model,
            tokens_in=usage.get("input_tokens"),
            tokens_out=usage.get("output_tokens"),
        )


def get_llm_client(provider: str | None = None) -> LLMClient:
    """Return the chat client for the configured (or given) provider.

    Args:
        provider: "lmstudio", "ollama" or "openai". Defaults to the
            LLM_PROVIDER env var, then "lmstudio".

    Raises:
        ValueError: unknown provider, LLM_MODEL not set, no LLM_API_KEY
            for openai, LLM_TEMPERATURE not a number
            or LLM_SEED not an integer.
    """
    provider = provider or os.environ.get("LLM_PROVIDER") or "lmstudio"
    if provider not in DEFAULT_BASE_URLS:
        raise ValueError("Unknown LLM_PROVIDER (expected lmstudio, ollama or openai)")
    model = os.environ.get("LLM_MODEL")
    if not model:
        raise ValueError("Set LLM_MODEL to the model to use (see .env.example)")
    api_key = os.environ.get("LLM_API_KEY") or None
    if provider == "openai" and not api_key:
        raise ValueError("LLM_PROVIDER=openai needs LLM_API_KEY")
    temperature = os.environ.get("LLM_TEMPERATURE") or None
    if temperature is not None:
        try:
            temperature = float(temperature)
        except ValueError:
            raise ValueError("LLM_TEMPERATURE must be a number") from None
    try:
        seed = int(os.environ.get("LLM_SEED") or DEFAULT_SEED)
    except ValueError:
        raise ValueError("LLM_SEED must be an integer") from None
    return OpenAICompatibleClient(
        provider=provider,
        base_url=os.environ.get("LLM_BASE_URL") or DEFAULT_BASE_URLS[provider],
        model=model,
        api_key=api_key,
        timeout=float(os.environ.get("LLM_TIMEOUT_SECONDS", "120")),
        temperature=temperature,
        seed=seed,
    )
