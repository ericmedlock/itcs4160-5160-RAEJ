"""
Abstract base class defining the common LLM interface.

Every component that needs an LLM (app.controller.foreign_parser,
app.controller.translator, grammar concept identification) should depend
on this interface only, never on a provider SDK directly, so backends
can be swapped via the LLM_PROVIDER env var without touching call sites.

Each concrete adapter (ollama_adapter.py, lmstudio_adapter.py,
openai_adapter.py) wraps a LangChain chat model (langchain-ollama,
langchain-openai) rather than calling a provider SDK directly. LangChain
is used for its provider-agnostic chat model interface, prompt templates
(app.controller.translator), and vector store integration
(app.services.vector_service) — this ABC stays the thin, stable surface
the rest of the app depends on, so swapping or upgrading the LangChain
integration underneath never touches call sites.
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
