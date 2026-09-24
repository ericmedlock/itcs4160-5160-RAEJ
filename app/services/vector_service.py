"""
Vector DB query interface (Postgres + pgvector).

Stores embeddings of dictionary glosses for semantic matching between
English terms and target-language words. Backed by langchain_postgres'
PGVector vector store wrapper, so similarity search and upserts go
through LangChain's retriever interface rather than hand-rolled SQL.
A lookup miss (no match above similarity threshold) should route through
app.controller.fallback rather than fail silently.
"""

from app.models.schemas import DictionaryEntry


def semantic_search(query_text: str, top_k: int = 5) -> list[DictionaryEntry]:
    """Embed query_text and return the top_k nearest dictionary entries by gloss similarity.

    Returns an empty list if nothing is found within the similarity
    threshold; callers should route that to
    app.controller.fallback.handle_no_match.
    """
    raise NotImplementedError


def embed_text(text: str) -> list[float]:
    """Generate an embedding vector for the given text."""
    raise NotImplementedError
