"""
Common LLM interface.

Every component that needs an LLM (app.controller.translator, later the
foreign parser) depends on this interface only, never on a provider SDK,
so the backend can be switched with the LLM_PROVIDER env var without
touching call sites. The one implementation (app.llm.client) talks to any
OpenAI-compatible server: LM Studio, Ollama or the OpenAI API.

Embeddings are not part of this interface; they live in
app.ingestion.embedder.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from langchain_core.messages import BaseMessage


class LLMError(Exception):
    """The LLM could not be reached, rejected the request, or returned an error."""


class LLMRejected(LLMError):
    """The server answered but refused the request (HTTP 400), e.g. a prompt longer than the model's loaded
    context window. Not an outage: retrying will not help until the setup changes."""


@dataclass(frozen=True)
class LLMReply:
    text: str  # final answer, reasoning markup stripped
    model: str  # model name reported by the server
    tokens_in: int | None = None
    tokens_out: int | None = None


class LLMClient(ABC):
    """Common interface for a chat model backend."""

    provider: str
    model: str

    @abstractmethod
    def generate(self, messages: list[BaseMessage]) -> LLMReply:
        """Send chat messages and return the final answer.

        Raises:
            LLMError: on any connection, auth or API error.
        """
        raise NotImplementedError
