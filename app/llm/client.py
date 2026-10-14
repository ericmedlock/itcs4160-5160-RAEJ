"""
LLM client factory.

Reads the LLM_PROVIDER env var (lmstudio | ollama | openai) and returns
the matching adapter. This is the single entry point every other
component (app.controller.foreign_parser, app.controller.translator,
grammar concept identification) should use to obtain an LLMClient —
never call a provider SDK or a langchain_* chat model class directly
from elsewhere; go through the adapters in this package instead.
"""

import os

from app.llm.base import LLMClient
from app.llm.lmstudio_adapter import LMStudioAdapter
from app.llm.ollama_adapter import OllamaAdapter
from app.llm.openai_adapter import OpenAIAdapter

_PROVIDERS = {
    "lmstudio": LMStudioAdapter,
    "ollama": OllamaAdapter,
    "openai": OpenAIAdapter,
}


def get_llm_client(provider: str | None = None) -> LLMClient:
    """Return the LLMClient adapter for the configured (or given) provider.

    Args:
        provider: one of "lmstudio", "ollama", "openai". Defaults to the
            LLM_PROVIDER env var.

    Raises:
        ValueError: if the provider name is not recognized.
    """
    provider = provider or os.environ.get("LLM_PROVIDER", "lmstudio")
    adapter_cls = _PROVIDERS.get(provider)
    if adapter_cls is None:
        raise ValueError(f"Unknown LLM_PROVIDER: {provider!r}")
    return adapter_cls()
