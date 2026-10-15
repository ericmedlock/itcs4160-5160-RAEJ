"""Write one fact_translation row (analytics star schema) per translation, and one dim_run row per evaluation run."""

import datetime as dt
import json


def register_run(conn, *, tag: str, suite: str, context_length: int | None = None, settings: dict | None = None) -> int:
    """One dim_run row per evaluation run. Re-running under the same tag replaces that run's fact rows."""
    with conn.cursor() as cur:
        cur.execute(
            """INSERT INTO dim_run (tag, suite, context_length, settings) VALUES (%s, %s, %s, %s)
               ON CONFLICT (tag) DO UPDATE SET suite = EXCLUDED.suite, context_length = EXCLUDED.context_length,
                   settings = EXCLUDED.settings, started_at = now()
               RETURNING run_id""",
            (tag, suite, context_length, json.dumps(settings or {})),
        )
        run_id = cur.fetchone()[0]
        cur.execute("DELETE FROM fact_translation WHERE run_id = %s", (run_id,))
    conn.commit()
    return run_id


def log_translation(conn, *, lang_id: int, provider: str, model: str, prompt_version: str, template_hash: str,
                    direction: str, retrieval_enabled: bool, source_text: str, output_text: str | None,
                    latency_ms: int | None, tokens_in: int | None = None, tokens_out: int | None = None,
                    oov_count: int | None = None, e2_accuracy: float | None = None, e3_roundtrip: float | None = None,
                    run_id: int | None = None, context_mode: str | None = None, item_id: str | None = None,
                    reference_text: str | None = None, exact_match: bool | None = None, similarity: float | None = None,
                    validity: float | None = None, status: str | None = None, day: dt.date | None = None) -> int:
    day = day or dt.date.today()
    context_mode = context_mode or ("rag" if retrieval_enabled else "no_retrieval")
    date_key = int(day.strftime("%Y%m%d"))
    with conn.cursor() as cur:
        cur.execute(
            """INSERT INTO dim_model (provider, model_name) VALUES (%s, %s)
               ON CONFLICT (provider, model_name) DO UPDATE SET model_name = EXCLUDED.model_name RETURNING model_id""",
            (provider, model),
        )
        model_id = cur.fetchone()[0]
        cur.execute(
            """INSERT INTO dim_prompt (version, template_hash) VALUES (%s, %s)
               ON CONFLICT (version) DO UPDATE SET template_hash = EXCLUDED.template_hash RETURNING prompt_id""",
            (f"{prompt_version}-{template_hash[:8]}", template_hash),
        )
        prompt_id = cur.fetchone()[0]
        cur.execute(
            """INSERT INTO dim_date (date_key, day, year, month, iso_week) VALUES (%s, %s, %s, %s, %s)
               ON CONFLICT (date_key) DO NOTHING""",
            (date_key, day, day.year, day.month, day.isocalendar().week),
        )
        cur.execute(
            """INSERT INTO fact_translation (date_key, lang_id, model_id, prompt_id, direction, retrieval_enabled, source_text,
                   output_text, latency_ms, tokens_in, tokens_out, oov_count, e2_accuracy, e3_roundtrip,
                   run_id, context_mode, item_id, reference_text, exact_match, similarity, validity, status)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               RETURNING translation_id""",
            (date_key, lang_id, model_id, prompt_id, direction, retrieval_enabled, source_text, output_text, latency_ms,
             tokens_in, tokens_out, oov_count, e2_accuracy, e3_roundtrip,
             run_id, context_mode, item_id, reference_text, exact_match, similarity, validity, status),
        )
        translation_id = cur.fetchone()[0]
    conn.commit()
    return translation_id
