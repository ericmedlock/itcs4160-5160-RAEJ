"""Embed gold.sense_doc.embed_text into sense_embedding, only for missing or changed rows."""

import os
import time

import psycopg2
from psycopg2.extras import execute_values

from db.connection import connect


def schema_dimension(cur) -> int:
    """N from sense_embedding.embedding vector(N)."""
    cur.execute("SELECT atttypmod FROM pg_attribute WHERE attrelid = 'public.sense_embedding'::regclass AND attname = 'embedding'")
    return cur.fetchone()[0]


def _embed_with_retries(embedder, texts: list[str], retries: int) -> list[list[float]]:
    for attempt in range(1, retries + 1):
        try:
            return embedder.embed_documents(texts)
        except Exception:
            if attempt == retries:
                raise
            time.sleep(2 ** attempt)
    return []


def embed_missing(lang_code: str, embedder, conn_params: dict | None = None, batch_size: int | None = None, retries: int = 3) -> dict:
    batch_size = batch_size or int(os.environ.get("EMBED_BATCH_SIZE", "64"))
    started = time.perf_counter()
    conn = psycopg2.connect(**conn_params) if conn_params else connect()
    try:
        with conn.cursor() as cur:
            dim = schema_dimension(cur)
            cur.execute(
                """SELECT sd.sense_id, sd.embed_text
                   FROM gold.sense_doc sd
                   JOIN lang l ON l.lang_id = sd.lang_id
                   LEFT JOIN sense_embedding se ON se.sense_id = sd.sense_id AND se.model = %s
                   WHERE l.code = %s AND (se.sense_id IS NULL OR md5(se.embed_text) <> sd.embed_hash)
                   ORDER BY sd.sense_id""",
                (embedder.model, lang_code),
            )
            todo = cur.fetchall()
        embedded = batches = 0
        for start in range(0, len(todo), batch_size):
            batch = todo[start:start + batch_size]
            vectors = _embed_with_retries(embedder, [text for _, text in batch], retries)
            for vector in vectors:
                if len(vector) != dim:
                    raise ValueError(
                        f"embedding model {embedder.model!r} returned {len(vector)} dimensions but sense_embedding is vector({dim}); "
                        "change the model or the schema"
                    )
            with conn.cursor() as cur:
                execute_values(
                    cur,
                    """INSERT INTO sense_embedding (sense_id, model, embed_text, embedding) VALUES %s
                       ON CONFLICT (sense_id, model) DO UPDATE SET embed_text = EXCLUDED.embed_text, embedding = EXCLUDED.embedding""",
                    [(sense_id, embedder.model, text, "[" + ",".join(map(repr, vector)) + "]") for (sense_id, text), vector in zip(batch, vectors)],
                    template="(%s, %s, %s, %s::vector)",
                )
            conn.commit()
            embedded += len(batch)
            batches += 1
    finally:
        conn.close()
    return {"model": embedder.model, "dim": dim, "embedded": embedded, "batches": batches, "batch_size": batch_size,
            "seconds": round(time.perf_counter() - started, 2)}
