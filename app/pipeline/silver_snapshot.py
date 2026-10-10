"""Export one language's Silver tables from Postgres to data/silver/<lang>/<table>.parquet."""

from pathlib import Path

import psycopg2
import pyarrow as pa
import pyarrow.parquet as pq

from db.connection import connect

QUERIES = {
    "lang": "SELECT lang_id, code, name, source_meta::text AS source_meta FROM lang WHERE lang_id = %(lang)s",
    "pos": "SELECT pos_code, label, open_class FROM pos ORDER BY pos_code",
    "lexeme": """SELECT lexeme_id, lang_id, spelling, ipa, pos_code, raw_english, sense_count, is_polysemous_hub,
                        is_derived, source_row_hash
                 FROM lexeme WHERE lang_id = %(lang)s ORDER BY lexeme_id""",
    "sense": """SELECT s.sense_id, s.lexeme_id, s.sense_order, s.gloss, s.gloss_norm, s.qualifier
                FROM sense s JOIN lexeme x USING (lexeme_id) WHERE x.lang_id = %(lang)s ORDER BY s.sense_id""",
    "derivation": """SELECT d.derivation_id, d.derived_lexeme_id, d.english_head, d.recipe
                     FROM derivation d JOIN lexeme x ON x.lexeme_id = d.derived_lexeme_id
                     WHERE x.lang_id = %(lang)s ORDER BY d.derivation_id""",
    "derivation_part": """SELECT p.derivation_id, p.part_order, p.part_kind, p.base_lexeme_id, p.ref_text
                          FROM derivation_part p JOIN derivation d USING (derivation_id)
                          JOIN lexeme x ON x.lexeme_id = d.derived_lexeme_id
                          WHERE x.lang_id = %(lang)s ORDER BY 1, 2""",
    "grammar_rule": """SELECT rule_id, lang_id, rule_key, kind, concept_tags, doc::text AS doc_json, source_hash
                       FROM grammar_rule WHERE lang_id = %(lang)s ORDER BY rule_key""",
}
# Explicit types so nullable integer columns stay integers and all-null columns stay readable by Spark.
SCHEMAS = {
    "derivation_part": pa.schema([("derivation_id", pa.int64()), ("part_order", pa.int16()), ("part_kind", pa.string()),
                                  ("base_lexeme_id", pa.int64()), ("ref_text", pa.string())]),
    "sense": pa.schema([("sense_id", pa.int64()), ("lexeme_id", pa.int64()), ("sense_order", pa.int16()),
                        ("gloss", pa.string()), ("gloss_norm", pa.string()), ("qualifier", pa.string())]),
}


def export_silver(lang_code: str, data_dir: Path, conn_params: dict | None = None) -> dict[str, int]:
    out_dir = Path(data_dir) / "silver" / lang_code
    out_dir.mkdir(parents=True, exist_ok=True)
    conn = psycopg2.connect(**conn_params) if conn_params else connect()
    counts = {}
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT lang_id FROM lang WHERE code = %s", (lang_code,))
            row = cur.fetchone()
            if row is None:
                raise ValueError(f"language {lang_code!r} is not in the lang table; run ingestion first")
            for table, sql in QUERIES.items():
                cur.execute(sql, {"lang": row[0]})
                columns = [d.name for d in cur.description]
                records = [dict(zip(columns, values)) for values in cur.fetchall()]
                arrow = pa.Table.from_pylist(records, schema=SCHEMAS.get(table)) if records or table in SCHEMAS else pa.table({c: [] for c in columns})
                pq.write_table(arrow, out_dir / f"{table}.parquet")
                counts[table] = len(records)
    finally:
        conn.close()
    return counts
