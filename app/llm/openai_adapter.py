"""OpenAI API adapter (kept as an option; the prototype is built and tested on LM Studio only)."""

import os

import openai
from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI

from app.llm.base import LLMClient, LLMUnavailableError
from app.llm.lmstudio_adapter import message_text
from app.llm.reasoning import extract_final_answer


class OpenAIAdapter(LLMClient):
    provider = "openai"

    def __init__(self, api_key: str | None = None, model: str | None = None, temperature: float = 0.2, max_retries: int = 1):
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY")
        self.model = model or os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
        self.last_usage: dict | None = None
        self._embedder = None
        self._chat = ChatOpenAI(model=self.model, api_key=self.api_key, temperature=temperature,
                                timeout=float(os.environ.get("LLM_TIMEOUT_SECONDS", "120")), max_retries=max_retries)

    def generate(self, prompt, **kwargs) -> str:
        messages = [HumanMessage(prompt)] if isinstance(prompt, str) else prompt
        try:
            result = self._chat.invoke(messages, **kwargs)
        except (openai.APIConnectionError, openai.APIStatusError) as exc:
            raise LLMUnavailableError(f"OpenAI request failed: {exc}") from exc
        self.last_usage = getattr(result, "usage_metadata", None)
        return extract_final_answer(message_text(result.content))

    def embed(self, text: str) -> list[float]:
        if self._embedder is None:
            from app.llm.embeddings import get_embedder

            self._embedder = get_embedder("openai")
        return self._embedder.embed_documents([text])[0]
