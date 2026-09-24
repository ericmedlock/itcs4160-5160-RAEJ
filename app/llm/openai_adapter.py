"""
OpenAI API backend adapter.

Wraps langchain_openai.ChatOpenAI, talking to the hosted OpenAI API using
OPENAI_API_KEY / OPENAI_MODEL (see .env.example). Implements the common
LLMClient interface (app.llm.base).
"""

import os

from app.llm.base import LLMClient


class OpenAIAdapter(LLMClient):
    """LLMClient implementation backed by langchain_openai.ChatOpenAI."""

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY")
        self.model = model or os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
        # TODO: construct self._chat_model = ChatOpenAI(api_key=self.api_key, model=self.model)

    def generate(self, prompt: str, **kwargs) -> str:
        raise NotImplementedError

    def embed(self, text: str) -> list[float]:
        raise NotImplementedError
