"""LM Studio adapter: langchain_openai.ChatOpenAI against LM Studio's OpenAI-compatible server.

Ollama (app/llm/ollama_adapter.py) subclasses this: same OpenAI-compatible /v1 API, other env names and defaults.
Both return gpt-oss reasoning in a separate `reasoning` field that LangChain drops (verified, BUILD_LOG).
"""

import os

import openai
from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI

from app.llm.base import LLMClient, LLMUnavailableError
from app.llm.embeddings import provider_api_key
from app.llm.reasoning import extract_final_answer


def message_text(content) -> str:
    if isinstance(content, str):
        return content
    return "".join(part.get("text", "") if isinstance(part, dict) else str(part) for part in content or [])


class LMStudioAdapter(LLMClient):
    provider = "lmstudio"
    label = "LM Studio"
    env = "LMSTUDIO"
    default_base_url = "http://localhost:1234/v1"
    default_model = "openai/gpt-oss-20b"

    def __init__(self, base_url: str | None = None, model: str | None = None, temperature: float = 0.2,
                 timeout: float | None = None, max_retries: int = 1, reasoning_effort: str | None = None, http_client=None):
        self.base_url = base_url or os.environ.get(f"{self.env}_BASE_URL", self.default_base_url)
        self.model = model or os.environ.get(f"{self.env}_MODEL", self.default_model)
        self.reasoning_effort = reasoning_effort or os.environ.get(f"{self.env}_REASONING_EFFORT", "low")
        self.last_usage: dict | None = None
        self._embedder = None
        self._chat = ChatOpenAI(
            model=self.model,
            base_url=self.base_url,
            api_key=provider_api_key(self.provider),
            temperature=temperature,
            timeout=timeout or float(os.environ.get("LLM_TIMEOUT_SECONDS", "120")),
            max_retries=max_retries,
            reasoning_effort=self.reasoning_effort,
            http_client=http_client,
        )

    def generate(self, prompt, **kwargs) -> str:
        messages = [HumanMessage(prompt)] if isinstance(prompt, str) else prompt
        try:
            result = self._chat.invoke(messages, **kwargs)
        except openai.APIConnectionError as exc:
            raise LLMUnavailableError(f"{self.label} is not reachable at {self.base_url} ({exc.__class__.__name__}). Is it running with {self.model} loaded?") from exc
        except openai.APIStatusError as exc:
            raise LLMUnavailableError(f"{self.label} returned HTTP {exc.status_code}: {exc.message}") from exc
        self.last_usage = getattr(result, "usage_metadata", None)
        return extract_final_answer(message_text(result.content))

    def embed(self, text: str) -> list[float]:
        if self._embedder is None:
            from app.llm.embeddings import get_embedder

            self._embedder = get_embedder(self.provider)
        return self._embedder.embed_documents([text])[0]
