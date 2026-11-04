"""Load team-supplied grammar conventions (SCRUM-122) as grammar rules.

Conventions are decisions the team made where the source grammar is
silent (e.g. possessive word order). They live in a JSON file, not in
Yopowi.vulgar, so they don't go through the grammar parser. Run this after
app.ingestion.run_ingestion; load_grammar's prune leaves kind 'convention'
alone, so re-running the ingestion does not remove them.

    python -m app.ingestion.load_conventions [--file data/conlang/yopowi_conventions.json]
"""

import argparse
import json
from pathlib import Path

from psycopg2.extras import Json

from app.ingestion.parse_grammar import make_grammar_rule
from app.models.schemas import GrammarRule
from db.init_db import connect

DEFAULT_FILE = Path(__file__).resolve().parents[2] / "data/conlang/yopowi_conventions.json"


def read_conventions(path: Path) -> tuple[str, list[GrammarRule]]:
    """The file's lang code and one kind='convention' rule per entry (doc = the entry minus key and tags)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rules = []
    for entry in data["conventions"]:
        doc = {k: v for k, v in entry.items() if k not in ("rule_key", "concept_tags")}
        rules.append(make_grammar_rule(entry["rule_key"], "convention", entry["concept_tags"], doc))
    return data["lang"], rules


def load_conventions(conn, lang_id: int, rules: list[GrammarRule]) -> int:
    """Upsert the conventions on (lang_id, rule_key); identical rows are left untouched."""
    with conn.cursor() as cursor:
        for rule in rules:
            cursor.execute(
                """
                INSERT INTO grammar_rule (lang_id, rule_key, kind, concept_tags, doc, source_hash)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (lang_id, rule_key)
                DO UPDATE SET
                    kind = EXCLUDED.kind,
                    concept_tags = EXCLUDED.concept_tags,
                    doc = EXCLUDED.doc,
                    source_hash = EXCLUDED.source_hash
                WHERE (grammar_rule.kind, grammar_rule.concept_tags, grammar_rule.doc, grammar_rule.source_hash)
                    IS DISTINCT FROM
                      (EXCLUDED.kind, EXCLUDED.concept_tags, EXCLUDED.doc, EXCLUDED.source_hash)
                """,
                (lang_id, rule.rule_key, rule.kind, rule.concept_tags, Json(rule.doc), rule.source_hash),
            )
    return len(rules)


def run(path: Path = DEFAULT_FILE) -> dict[str, object]:
    """Load the file in one transaction; the language must already be ingested."""
    lang_code, rules = read_conventions(path)
    conn = connect()
    try:
        with conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT lang_id FROM lang WHERE code = %s", (lang_code,))
                row = cursor.fetchone()
            if row is None:
                raise SystemExit(f"Language '{lang_code}' is not loaded; run app.ingestion.run_ingestion first.")
            count = load_conventions(conn, row[0], rules)
        return {"language": lang_code, "conventions": count}
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Load team grammar conventions (SCRUM-122).")
    parser.add_argument("--file", type=Path, default=DEFAULT_FILE)
    args = parser.parse_args()
    print(json.dumps(run(args.file), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
