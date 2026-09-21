"""
Abstract base class defining the common LLM interface.

Every component that needs an LLM (app.controller.foreign_parser,
app.controller.translator, grammar concept identification) should depend
on this interface only, never on a provider SDK directly, so backends
can be swapped via the LLM_PROVIDER env var without touching call sites.
"""

from abc import ABC, abstractmethod


class LLMClient(ABC):
    """Common interface implemented by each backend adapter."""

    @abstractmethod
    def generate(self, prompt: str, **kwargs) -> str:
        """Generate a text completion for the given prompt."""
        raise NotImplementedError

    @abstractmethod
    def embed(self, text: str) -> list[float]:
        """Generate an embedding vector for the given text.

        Not every backend may support embeddings well; raise
        NotImplementedError in adapters where this isn't applicable.
        """
        raise NotImplementedError
