"""
Analytics logging: one fact_translation row per translation call
(star schema in db/analytics_schema.sql).

The dimension rows (date, model, prompt) are upserted first with
ON CONFLICT DO NOTHING, then the fact row looks their ids up by natural
key, all in the caller's transaction.
"""

from datetime import date

DIM_DATE_SQL = (
    "INSERT INTO dim_date (date_key, day, year, month, iso_week)\n"
    "VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING"
)
DIM_MODEL_SQL = "INSERT INTO dim_model (provider, model_name) VALUES (%s, %s) ON CONFLICT DO NOTHING"
DIM_PROMPT_SQL = "INSERT INTO dim_prompt (version, template_hash) VALUES (%s, %s) ON CONFLICT DO NOTHING"

# retrieval_enabled: TRUE for RAG, FALSE for the full-context baseline (SCRUM-127).
# Both modes use the same template, so this column is what tells them apart.
FACT_SQL = """
INSERT INTO fact_translation (
    date_key, lang_id, model_id, prompt_id, direction, retrieval_enabled,
    source_text, output_text, latency_ms, tokens_in, tokens_out, oov_count
)
SELECT %s, l.lang_id, m.model_id, p.prompt_id, %s, %s, %s, %s, %s, %s, %s, %s
FROM lang AS l, dim_model AS m, dim_prompt AS p
WHERE l.code = %s
  AND m.provider = %s AND m.model_name = %s
  AND p.version = %s AND p.template_hash = %s
RETURNING translation_id
"""


def log_translation(
    conn,
    *,
    lang: str,
    provider: str,
    model_name: str,
    prompt_version: str,
    template_hash: str,
    direction: str,
    source_text: str,
    output_text: str | None,
    latency_ms: int | None,
    tokens_in: int | None,
    tokens_out: int | None,
    oov_count: int,
    retrieval_enabled: bool = True,
    day: date | None = None,
) -> int:
    """Insert one fact_translation row (and any missing dim rows); return its translation_id.

    `retrieval_enabled` is False for a full-context (SCRUM-127) call.
    The caller commits (e.g. `with conn:`). Raises ValueError for an
    unknown lang, psycopg2.Error if the analytics tables are missing.
    """
    day = day or date.today()
    date_key = int(day.strftime("%Y%m%d"))
    with conn.cursor() as cur:
        cur.execute(DIM_DATE_SQL, (date_key, day, day.year, day.month, day.isocalendar().week))
        cur.execute(DIM_MODEL_SQL, (provider, model_name))
        cur.execute(DIM_PROMPT_SQL, (prompt_version, template_hash))
        cur.execute(FACT_SQL, (
            date_key, direction, retrieval_enabled, source_text, output_text, latency_ms,
            tokens_in, tokens_out, oov_count,
            lang, provider, model_name, prompt_version, template_hash,
        ))
        row = cur.fetchone()
    if row is None:
        raise ValueError(f"Unknown language: {lang!r}")
    return row[0]
