"""Write one fact_translation row (analytics star schema) per translation."""

import datetime as dt


def log_translation(conn, *, lang_id: int, provider: str, model: str, prompt_version: str, template_hash: str,
                    direction: str, retrieval_enabled: bool, source_text: str, output_text: str | None,
                    latency_ms: int | None, tokens_in: int | None = None, tokens_out: int | None = None,
                    oov_count: int | None = None, e2_accuracy: float | None = None, e3_roundtrip: float | None = None,
                    day: dt.date | None = None) -> int:
    day = day or dt.date.today()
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
                   output_text, latency_ms, tokens_in, tokens_out, oov_count, e2_accuracy, e3_roundtrip)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING translation_id""",
            (date_key, lang_id, model_id, prompt_id, direction, retrieval_enabled, source_text, output_text, latency_ms,
             tokens_in, tokens_out, oov_count, e2_accuracy, e3_roundtrip),
        )
        translation_id = cur.fetchone()[0]
    conn.commit()
    return translation_id
