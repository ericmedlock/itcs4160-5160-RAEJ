"""
Build-time: generate embeddings for dictionary glosses and load them into
the Vector DB, linked to the corresponding Dictionary DB entries by ID.
Uses LangChain's PGVector vector store (langchain_postgres) to write
embeddings, so upserts go through the same abstraction
app.services.vector_service reads from.

Must be idempotent: re-running against unchanged source data should not
create duplicate vector rows.
"""

from app.models.schemas import DictionaryEntry


def embed_and_index(entries: list[DictionaryEntry]) -> int:
    """Generate embeddings for each entry's gloss and upsert into the Vector DB.

    Args:
        entries: dictionary entries (already loaded into Postgres) to
            embed and index.

    Returns:
        Number of vector rows written/updated.
    """
    raise NotImplementedError
