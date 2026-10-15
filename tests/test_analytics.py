"""Analytics star schema: evaluation runs (dim_run) and per-row evaluation fields on fact_translation."""

import pytest

from app.analytics import log_translation, register_run

pytestmark = pytest.mark.db


@pytest.fixture
def lang_id(pg_conn):
    with pg_conn.cursor() as cur:
        cur.execute("INSERT INTO lang (code, name) VALUES ('analytics_test', 'T') ON CONFLICT (code) DO UPDATE SET name = 'T' RETURNING lang_id")
        lang_id = cur.fetchone()[0]
    pg_conn.commit()
    yield lang_id
    pg_conn.rollback()
    with pg_conn.cursor() as cur:  # other tests expect exactly one language in the shared test database
        cur.execute("DELETE FROM fact_translation WHERE lang_id = %s", (lang_id,))
        cur.execute("DELETE FROM lang WHERE lang_id = %s", (lang_id,))
    pg_conn.commit()


def _log(conn, lang_id, **kwargs):
    base = dict(lang_id=lang_id, provider="ollama", model="gpt-oss:20b", prompt_version="v1", template_hash="abc12345",
                direction="en_to_target", retrieval_enabled=True, source_text="I eat bread.", output_text="kid chakhipkhe ngahki",
                latency_ms=10)
    return log_translation(conn, **{**base, **kwargs})


def test_register_run_is_idempotent_and_a_rerun_replaces_its_rows(pg_conn, lang_id):
    run_id = register_run(pg_conn, tag="gold_t", suite="gold", context_length=49152, settings={"think": "low"})
    _log(pg_conn, lang_id, run_id=run_id)
    again = register_run(pg_conn, tag="gold_t", suite="gold", context_length=49152, settings={"think": "low"})
    assert again == run_id
    with pg_conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM fact_translation WHERE run_id = %s", (run_id,))
        assert cur.fetchone()[0] == 0  # a rerun under the same tag starts clean
        cur.execute("SELECT suite, context_length, settings->>'think' FROM dim_run WHERE run_id = %s", (run_id,))
        assert cur.fetchone() == ("gold", 49152, "low")


def test_log_translation_writes_evaluation_fields(pg_conn, lang_id):
    run_id = register_run(pg_conn, tag="gold_fields", suite="gold", context_length=49152)
    tid = _log(pg_conn, lang_id, run_id=run_id, retrieval_enabled=False, context_mode="full_context", item_id="gs-001",
               reference_text="Kid chakhipkhe ngahki.", exact_match=True, similarity=1.0, validity=1.0, status="OK")
    with pg_conn.cursor() as cur:
        cur.execute("""SELECT run_id, context_mode, item_id, reference_text, exact_match, similarity, validity, status
                       FROM fact_translation WHERE translation_id = %s""", (tid,))
        assert cur.fetchone() == (run_id, "full_context", "gs-001", "Kid chakhipkhe ngahki.", True, 1.0, 1.0, "OK")


def test_context_mode_defaults_from_retrieval_flag(pg_conn, lang_id):
    on, off = _log(pg_conn, lang_id), _log(pg_conn, lang_id, retrieval_enabled=False)
    with pg_conn.cursor() as cur:
        cur.execute("SELECT translation_id, context_mode, run_id FROM fact_translation WHERE translation_id IN (%s, %s) ORDER BY 1", (on, off))
        assert cur.fetchall() == [(on, "rag", None), (off, "no_retrieval", None)]


def test_run_eval_rows_carry_run_item_and_validity(pg_conn, lang_id):
    from types import SimpleNamespace

    import evaluation.run_eval as run_eval

    run_id = register_run(pg_conn, tag="standard_t", suite="standard", context_length=8192)
    engine = SimpleNamespace(registry=SimpleNamespace(lang_id=lang_id), llm=SimpleNamespace(model="gpt-oss:20b"))
    rt_row = {"id": "s01", "english": "I eat bread.", "forward": "kid chakhipkhe ngahki", "rt": 1.0, "yv": 1.0,
              "timings": {"total_ms": 5}}
    e2_row = {"gloss": "bread", "output": "ngahki", "correct": True}
    error_row = {"id": "s02", "english": "x", "rt": 0.0, "yv": 0.0, "error": "RuntimeError: boom"}
    run_eval._log(pg_conn, engine, "ollama", rt_row, True, run_id=run_id)
    run_eval._log(pg_conn, engine, "ollama", e2_row, True, e2=1.0, run_id=run_id)
    run_eval._log(pg_conn, engine, "ollama", error_row, False, run_id=run_id)
    with pg_conn.cursor() as cur:
        cur.execute("""SELECT item_id, context_mode, validity, e3_roundtrip, e2_accuracy, status FROM fact_translation
                       WHERE run_id = %s ORDER BY translation_id""", (run_id,))
        assert cur.fetchall() == [("s01", "rag", 1.0, 1.0, None, "OK"), ("bread", "rag", None, None, 1.0, "OK"),
                                  ("s02", "no_retrieval", 0.0, 0.0, None, "ERROR")]
