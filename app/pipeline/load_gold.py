"""Load data/gold/<lang>/<table>/ Parquet into the Postgres gold schema (replace this language's rows)."""

from pathlib import Path

import psycopg2
import pyarrow.parquet as pq
from psycopg2.extras import execute_values

from db.connection import connect

COLUMNS = {
    "sense_doc": ["sense_id", "lexeme_id", "lang_id", "embed_text", "embed_hash"],
    "gloss_lookup": ["lang_id", "gloss_norm", "rank", "lexeme_id", "sense_id", "spelling", "pos_code", "sense_count", "qualifier"],
    "grammar_snippet": ["lang_id", "concept_tag", "rule_keys", "snippet"],
    "lexicon_stats": ["lang_id", "pos_code", "polysemy_bucket", "lexemes", "senses", "avg_senses"],
}


def load_gold(lang_code: str, data_dir: Path, conn_params: dict | None = None) -> dict[str, int]:
    gold = Path(data_dir) / "gold" / lang_code
    conn = psycopg2.connect(**conn_params) if conn_params else connect()
    counts = {}
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT lang_id FROM lang WHERE code = %s", (lang_code,))
            lang_id = cur.fetchone()[0]
            for table, columns in COLUMNS.items():
                rows = pq.read_table(gold / table, columns=columns).to_pylist()
                cur.execute(f"DELETE FROM gold.{table} WHERE lang_id = %s", (lang_id,))
                if rows:
                    execute_values(
                        cur,
                        f"INSERT INTO gold.{table} ({', '.join(columns)}) VALUES %s",
                        [tuple(row[c] for c in columns) for row in rows],
                        page_size=1000,
                    )
                counts[table] = len(rows)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return counts
