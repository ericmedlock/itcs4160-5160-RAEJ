"""Embedding clients (LangChain OpenAIEmbeddings against LM Studio or OpenAI)."""

import os

from langchain_openai import OpenAIEmbeddings


class LangChainEmbedder:
    def __init__(self, model: str, client: OpenAIEmbeddings):
        self.model = model
        self._client = client

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._client.embed_documents(texts)


def lmstudio_api_key() -> str:
    # LM Studio ignores the key unless "Require API key" is on in its server settings.
    return os.environ.get("LMSTUDIO_API_KEY") or "lm-studio"


def lmstudio_embed_model() -> str:
    return os.environ.get("LMSTUDIO_EMBED_MODEL") or os.environ.get("LMSTUDIO_EMBEDDING_MODEL") or "text-embedding-nomic-embed-text-v1.5"


def get_embedder(provider: str | None = None) -> LangChainEmbedder:
    provider = provider or os.environ.get("EMBEDDING_PROVIDER", "lmstudio")
    if provider == "lmstudio":
        model = lmstudio_embed_model()
        # LM Studio rejects pre-tokenized input ("'input' field must be a string or an array of strings"),
        # so LangChain's token-length check (which sends token ids) must be off.
        client = OpenAIEmbeddings(
            model=model,
            base_url=os.environ.get("LMSTUDIO_BASE_URL", "http://localhost:1234/v1"),
            api_key=lmstudio_api_key(),
            check_embedding_ctx_length=False,
            timeout=60,
            max_retries=2,
        )
        return LangChainEmbedder(model, client)
    if provider == "openai":
        model = os.environ.get("OPENAI_EMBED_MODEL", "text-embedding-3-small")
        client = OpenAIEmbeddings(model=model, api_key=os.environ.get("OPENAI_API_KEY"),
                                  dimensions=int(os.environ.get("EMBEDDING_DIM", "768")), timeout=60, max_retries=2)
        return LangChainEmbedder(model, client)
    raise ValueError(f"Unknown EMBEDDING_PROVIDER: {provider!r}")
