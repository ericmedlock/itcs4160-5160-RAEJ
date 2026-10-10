"""Common LLM interface.

Callers (translator, router, evaluation) depend on LLMClient only, never on a provider SDK, so the
backend is a LLM_PROVIDER setting. Each adapter wraps a LangChain chat model (langchain-openai).
"""

from abc import ABC, abstractmethod


class LLMUnavailableError(RuntimeError):
    """The LLM backend could not be reached or refused the request (shown to the user, not a 500)."""


class LLMClient(ABC):
    model: str

    @abstractmethod
    def generate(self, prompt, **kwargs) -> str:
        """Return only the model's final answer (no reasoning text). prompt: a string or a list of chat messages."""

    @abstractmethod
    def embed(self, text: str) -> list[float]:
        """Return one embedding vector."""
