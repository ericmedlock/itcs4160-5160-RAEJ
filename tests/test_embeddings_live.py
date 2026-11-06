# Read-only checks against a database that has already been embedded.
# They connect to the real Postgres (POSTGRES_* in .env) and the real
# embedding server, so they only run when RAEJ_LIVE_DB=1 is set.
import os

import pytest
from dotenv import load_dotenv

from app.ingestion.embedder import Embedder
from app.services.vector_service import semantic_search
from db.init_db import connect

load_dotenv()

LANG = "yopowi"

pytestmark = pytest.mark.skipif(
    os.getenv("RAEJ_LIVE_DB") != "1",
    reason="Set RAEJ_LIVE_DB=1 to check the real embedded database.",
)


@pytest.fixture(scope="module")
def conn():
    conn = connect()
    yield conn
    conn.close()


@pytest.fixture(scope="module")
def model_key():
    return Embedder().model_key


def test_every_sense_has_an_embedding(conn, model_key):
    # Each Yopowi sense should have exactly one row for this model.
    with conn, conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                COUNT(*),
                COUNT(e.sense_id)
            FROM sense AS s
            JOIN lexeme AS x
                ON x.lexeme_id = s.lexeme_id
            JOIN lang AS l
                ON l.lang_id = x.lang_id
            LEFT JOIN sense_embedding AS e
                ON e.sense_id = s.sense_id
               AND e.model = %s
            WHERE l.code = %s
            """,
            (model_key, LANG),
        )
        senses, embedded = cursor.fetchone()

    assert senses > 0
    assert embedded == senses


def test_vectors_are_768_d_and_not_zero(conn, model_key):
    with conn, conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                COUNT(*) FILTER (WHERE vector_dims(embedding) <> 768),
                COUNT(*) FILTER (WHERE vector_norm(embedding) = 0)
            FROM sense_embedding
            WHERE model = %s
            """,
            (model_key,),
        )
        wrong_size, zero = cursor.fetchone()

    assert wrong_size == 0
    assert zero == 0


def test_embed_text_has_document_prefix(conn, model_key):
    with conn, conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT COUNT(*)
            FROM sense_embedding
            WHERE model = %s
              AND embed_text NOT LIKE 'search_document: %%'
            """,
            (model_key,),
        )
        (unprefixed,) = cursor.fetchone()

    assert unprefixed == 0


def test_gloss_finds_its_own_word(conn):
    # Search for a few real glosses by vector only.
    # The word that owns each gloss should be in the top 5.
    with conn, conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT x.lexeme_id, s.gloss
            FROM sense AS s
            JOIN lexeme AS x
                ON x.lexeme_id = s.lexeme_id
            JOIN lang AS l
                ON l.lang_id = x.lang_id
            WHERE l.code = %s
            ORDER BY s.sense_id
            LIMIT 5
            """,
            (LANG,),
        )
        samples = cursor.fetchall()

    assert samples

    for lexeme_id, gloss in samples:
        with conn:
            results = semantic_search(
                gloss,
                lang=LANG,
                conn=conn,
                top_k=5,
                threshold=-1.0,
                vector_only=True,
            )

        assert results, gloss
        assert lexeme_id in [c.lexeme_id for c in results], gloss

        scores = [c.score for c in results]
        assert scores == sorted(scores, reverse=True)
