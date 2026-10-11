"""
LM Studio backend adapter (local).

LM Studio exposes an OpenAI-compatible local HTTP endpoint (see
LMSTUDIO_BASE_URL in .env.example), so this adapter wraps
langchain_openai.ChatOpenAI pointed at that local base URL, rather than a
separate LM Studio-specific SDK. Implements the common LLMClient
interface (app.llm.base).
"""

import os

from app.llm.base import LLMClient


class LMStudioAdapter(LLMClient):
    """LLMClient implementation backed by langchain_openai.ChatOpenAI against a local LM Studio server."""

    def __init__(self, base_url: str | None = None, model: str | None = None) -> None:
        self.base_url = base_url or os.environ.get(
            "LMSTUDIO_BASE_URL", "http://localhost:1234/v1"
        )
        self.model = model or os.environ.get("LMSTUDIO_MODEL", "local-model")
        # TODO: construct self._chat_model = ChatOpenAI(base_url=self.base_url, api_key=os.environ.get("LMSTUDIO_API_KEY") or "lm-studio", model=self.model)

    def generate(self, prompt: str, **kwargs) -> str:
        raise NotImplementedError

    def embed(self, text: str) -> list[float]:
        raise NotImplementedError
