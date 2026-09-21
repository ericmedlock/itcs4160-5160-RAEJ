"""
Ollama backend adapter (local).

Talks to a local Ollama server (see OLLAMA_HOST / OLLAMA_MODEL in
.env.example) via the `ollama` Python client. Implements the common
LLMClient interface (app.llm.base).
"""

import os

from app.llm.base import LLMClient


class OllamaAdapter(LLMClient):
    """LLMClient implementation backed by a local Ollama server."""

    def __init__(self, host: str | None = None, model: str | None = None) -> None:
        self.host = host or os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        self.model = model or os.environ.get("OLLAMA_MODEL", "llama3.2")

    def generate(self, prompt: str, **kwargs) -> str:
        raise NotImplementedError

    def embed(self, text: str) -> list[float]:
        raise NotImplementedError
