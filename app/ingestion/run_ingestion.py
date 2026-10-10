"""Load one language's dictionary + grammar into Postgres in a single transaction.

Usage:
    python -m app.ingestion.run_ingestion --lang-code <code> --lang-name <Name> \
        --dictionary <file.csv> --vulgar <file.vulgar>
"""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import psycopg2

from app.ingestion.load import delete_stale_lexemes, load_derivations, load_grammar, load_lexicon, upsert_lang
from app.ingestion.parse_dictionary import parse_derivations, parse_dictionary_source
from app.ingestion.parse_grammar import compute_collisions, parse_grammar_source
from app.models.schemas import IngestReport
from db.connection import connect

COUNT_QUERIES = {
    "lexeme": "SELECT count(*) FROM lexeme WHERE lang_id = %(lang)s",
    "sense": "SELECT count(*) FROM sense s JOIN lexeme x USING (lexeme_id) WHERE x.lang_id = %(lang)s",
    "polysemous_hubs": "SELECT count(*) FROM lexeme WHERE lang_id = %(lang)s AND is_polysemous_hub",
    "derived_lexemes": "SELECT count(*) FROM lexeme WHERE lang_id = %(lang)s AND is_derived",
    "derivation": "SELECT count(*) FROM derivation d JOIN lexeme x ON x.lexeme_id = d.derived_lexeme_id WHERE x.lang_id = %(lang)s",
    "derivation_part": """SELECT count(*) FROM derivation_part p JOIN derivation d USING (derivation_id)
                          JOIN lexeme x ON x.lexeme_id = d.derived_lexeme_id WHERE x.lang_id = %(lang)s""",
    "grammar_rule": "SELECT count(*) FROM grammar_rule WHERE lang_id = %(lang)s",
    "distinct_gloss_norm": "SELECT count(DISTINCT gloss_norm) FROM sense s JOIN lexeme x USING (lexeme_id) WHERE x.lang_id = %(lang)s",
}


def _sha1(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()


def run(lang_code: str, lang_name: str, dictionary_path: Path, vulgar_path: Path, conn_params: dict | None = None) -> IngestReport:
    dictionary_path, vulgar_path = Path(dictionary_path), Path(vulgar_path)
    warnings: list[str] = []
    lexemes = parse_dictionary_source(dictionary_path, lang_code)
    rules = parse_grammar_source(vulgar_path, lang_code, lang_name, warnings=warnings)
    rules += compute_collisions(rules, lexemes)
    derivations = parse_derivations(vulgar_path, lexemes, warnings=warnings)

    source_meta = {
        "files": [dictionary_path.name, vulgar_path.name],
        "file_sha1": {dictionary_path.name: _sha1(dictionary_path), vulgar_path.name: _sha1(vulgar_path)},
        "vulgar_version": json.loads(vulgar_path.read_text(encoding="utf-8")).get("version"),
        "ingested_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }

    conn = psycopg2.connect(**conn_params) if conn_params else connect()
    try:
        with conn.cursor() as cur:
            lang_id = upsert_lang(cur, lang_code, lang_name, source_meta)
            hash_to_id = load_lexicon(cur, lang_id, lexemes)
            stale = {"derivation": load_derivations(cur, lang_id, derivations, hash_to_id)}
            stale["lexeme"] = delete_stale_lexemes(cur, lang_id, [x.source_row_hash for x in lexemes])
            stale["grammar_rule"] = load_grammar(cur, lang_id, rules)
            counts = {}
            for name, sql in COUNT_QUERIES.items():
                cur.execute(sql, {"lang": lang_id})
                counts[name] = cur.fetchone()[0]
            cur.execute("SELECT kind, count(*) FROM grammar_rule WHERE lang_id = %s GROUP BY kind ORDER BY kind", (lang_id,))
            counts.update({f"grammar_rule.{kind}": n for kind, n in cur.fetchall()})
            # The app's LanguageRegistry refuses to start if what it loads differs from this.
            cur.execute("UPDATE lang SET source_meta = source_meta || jsonb_build_object('counts', %s::jsonb) WHERE lang_id = %s",
                        (json.dumps(counts), lang_id))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return IngestReport(
        lang_code=lang_code,
        counts=counts,
        stale_removed={"lexeme": stale["lexeme"], "derivation": stale["derivation"], "grammar_rule": stale["grammar_rule"]},
        warnings=warnings,
    )


def main(argv: list[str] | None = None) -> IngestReport:
    parser = argparse.ArgumentParser(description="Load a language's dictionary and grammar into Postgres.")
    parser.add_argument("--lang-code", required=True)
    parser.add_argument("--lang-name", required=True)
    parser.add_argument("--dictionary", required=True, type=Path)
    parser.add_argument("--vulgar", required=True, type=Path)
    args = parser.parse_args(argv)
    report = run(args.lang_code, args.lang_name, args.dictionary, args.vulgar)
    print(report.render())
    return report


if __name__ == "__main__":
    main()
