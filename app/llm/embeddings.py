"""Embedding clients (LangChain OpenAIEmbeddings against LM Studio, Ollama or OpenAI)."""

import os

from langchain_openai import OpenAIEmbeddings

# Local OpenAI-compatible servers: env prefix, default base URL, default embedding model, placeholder API key.
LOCAL_PROVIDERS = {
    "lmstudio": ("LMSTUDIO", "http://localhost:1234/v1", "text-embedding-nomic-embed-text-v1.5", "lm-studio"),
    "ollama": ("OLLAMA", "http://localhost:11434/v1", "nomic-embed-text", "ollama"),
}


class LangChainEmbedder:
    def __init__(self, model: str, client: OpenAIEmbeddings, provider: str, base_url: str | None = None):
        self.model = model
        self.provider = provider
        self.base_url = base_url
        self._client = client

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._client.embed_documents(texts)


def provider_api_key(provider: str) -> str:
    # LM Studio ignores the key unless "Require API key" is on in its server settings; Ollama ignores it.
    env, _, _, placeholder = LOCAL_PROVIDERS[provider]
    return os.environ.get(f"{env}_API_KEY") or placeholder


def lmstudio_embed_model() -> str:
    return os.environ.get("LMSTUDIO_EMBED_MODEL") or os.environ.get("LMSTUDIO_EMBEDDING_MODEL") or "text-embedding-nomic-embed-text-v1.5"


def get_embedder(provider: str | None = None) -> LangChainEmbedder:
    provider = provider or os.environ.get("EMBEDDING_PROVIDER", "lmstudio")
    if provider in LOCAL_PROVIDERS:
        env, default_url, default_model, _ = LOCAL_PROVIDERS[provider]
        model = lmstudio_embed_model() if provider == "lmstudio" else os.environ.get(f"{env}_EMBED_MODEL") or default_model
        base_url = os.environ.get(f"{env}_BASE_URL", default_url)
        # LM Studio and Ollama both reject pre-tokenized input (LM Studio: "'input' field must be a string or an array
        # of strings"; Ollama: "invalid input type"), so LangChain's token-length check (which sends token ids) is off.
        client = OpenAIEmbeddings(
            model=model,
            base_url=base_url,
            api_key=provider_api_key(provider),
            check_embedding_ctx_length=False,
            timeout=60,
            max_retries=2,
        )
        return LangChainEmbedder(model, client, provider, base_url)
    if provider == "openai":
        model = os.environ.get("OPENAI_EMBED_MODEL", "text-embedding-3-small")
        client = OpenAIEmbeddings(model=model, api_key=os.environ.get("OPENAI_API_KEY"),
                                  dimensions=int(os.environ.get("EMBEDDING_DIM", "768")), timeout=60, max_retries=2)
        return LangChainEmbedder(model, client, provider)
    raise ValueError(f"Unknown EMBEDDING_PROVIDER: {provider!r}")
