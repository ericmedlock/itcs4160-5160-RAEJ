"""
Ollama backend adapter (local).

Wraps langchain_ollama.ChatOllama (talking to a local Ollama server, see
OLLAMA_HOST / OLLAMA_MODEL in .env.example) behind the common LLMClient
interface (app.llm.base), so the rest of the app never imports
langchain_ollama directly.
"""

import os

from app.llm.base import LLMClient


class OllamaAdapter(LLMClient):
    """LLMClient implementation backed by langchain_ollama.ChatOllama."""

    def __init__(self, host: str | None = None, model: str | None = None) -> None:
        self.host = host or os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        self.model = model or os.environ.get("OLLAMA_MODEL", "llama3.2")
        # TODO: construct self._chat_model = ChatOllama(base_url=self.host, model=self.model)

    def generate(self, prompt: str, **kwargs) -> str:
        raise NotImplementedError

    def embed(self, text: str) -> list[float]:
        raise NotImplementedError
