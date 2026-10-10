"""Idempotent database writes for ingestion (INGESTION_SPEC.txt sections 5-7).

Every function takes an open cursor; the caller owns the transaction (one per language).
"""

from psycopg2.extras import Json, execute_values

from app.models.schemas import DerivationRecord, GrammarRuleRecord, LexemeRecord


def upsert_lang(cur, code: str, name: str, source_meta: dict) -> int:
    cur.execute(
        """INSERT INTO lang (code, name, source_meta) VALUES (%s, %s, %s)
           ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name, source_meta = EXCLUDED.source_meta
           RETURNING lang_id""",
        (code, name, Json(source_meta)),
    )
    return cur.fetchone()[0]


def load_lexicon(cur, lang_id: int, lexemes: list[LexemeRecord]) -> dict[str, int]:
    """Upsert lexemes and senses. Returns source_row_hash -> lexeme_id. Stale rows: see delete_stale_lexemes."""
    cur.execute("SELECT pos_code FROM pos")
    known = {row[0] for row in cur.fetchall()}
    unknown = sorted({x.pos_code for x in lexemes} - known)
    if unknown:
        raise ValueError(f"unknown part-of-speech code(s) {unknown}: add them to the pos table in db/init_db.py")

    rows = execute_values(
        cur,
        """INSERT INTO lexeme (lang_id, spelling, ipa, pos_code, raw_english, sense_count, source_row_hash)
           VALUES %s
           ON CONFLICT (lang_id, source_row_hash) DO UPDATE SET
               spelling = EXCLUDED.spelling, ipa = EXCLUDED.ipa, pos_code = EXCLUDED.pos_code,
               raw_english = EXCLUDED.raw_english, sense_count = EXCLUDED.sense_count
           RETURNING source_row_hash, lexeme_id""",
        [(lang_id, x.spelling, x.ipa, x.pos_code, x.raw_english, x.sense_count, x.source_row_hash) for x in lexemes],
        page_size=1000,
        fetch=True,
    )
    hash_to_id = dict(rows)

    execute_values(
        cur,
        """INSERT INTO sense (lexeme_id, sense_order, gloss, gloss_norm, qualifier) VALUES %s
           ON CONFLICT (lexeme_id, sense_order) DO UPDATE SET
               gloss = EXCLUDED.gloss, gloss_norm = EXCLUDED.gloss_norm, qualifier = EXCLUDED.qualifier""",
        [(hash_to_id[x.source_row_hash], s.sense_order, s.gloss, s.gloss_norm, s.qualifier) for x in lexemes for s in x.senses],
        page_size=1000,
    )
    cur.execute(
        """DELETE FROM sense s USING lexeme x
           WHERE s.lexeme_id = x.lexeme_id AND x.lang_id = %s AND s.sense_order > x.sense_count""",
        (lang_id,),
    )
    return hash_to_id


def delete_stale_lexemes(cur, lang_id: int, keep_hashes: list[str]) -> int:
    cur.execute("DELETE FROM lexeme WHERE lang_id = %s AND NOT (source_row_hash = ANY(%s))", (lang_id, keep_hashes))
    return cur.rowcount


def load_derivations(cur, lang_id: int, derivations: list[DerivationRecord], hash_to_id: dict[str, int]) -> int:
    """Upsert derivations, replace their parts, delete stale ones, set lexeme.is_derived. Returns stale count."""
    if derivations:
        rows = execute_values(
            cur,
            """INSERT INTO derivation (derived_lexeme_id, english_head, recipe) VALUES %s
               ON CONFLICT (derived_lexeme_id, english_head) DO UPDATE SET recipe = EXCLUDED.recipe
               RETURNING derived_lexeme_id, english_head, derivation_id""",
            [(hash_to_id[d.derived_row_hash], d.english_head, d.recipe) for d in derivations],
            page_size=1000,
            fetch=True,
        )
    else:
        rows = []
    ids = {(lexeme_id, head): derivation_id for lexeme_id, head, derivation_id in rows}
    derivation_ids = list(ids.values())

    cur.execute("DELETE FROM derivation_part WHERE derivation_id = ANY(%s)", (derivation_ids,))
    parts = [
        (ids[(hash_to_id[d.derived_row_hash], d.english_head)], p.part_order, p.part_kind,
         hash_to_id.get(p.base_row_hash) if p.base_row_hash else None, p.ref_text)
        for d in derivations for p in d.parts
    ]
    if parts:
        execute_values(
            cur,
            "INSERT INTO derivation_part (derivation_id, part_order, part_kind, base_lexeme_id, ref_text) VALUES %s",
            parts,
            page_size=1000,
        )
    cur.execute(
        """DELETE FROM derivation d USING lexeme x
           WHERE d.derived_lexeme_id = x.lexeme_id AND x.lang_id = %s AND NOT (d.derivation_id = ANY(%s))""",
        (lang_id, derivation_ids),
    )
    stale = cur.rowcount
    cur.execute(
        "UPDATE lexeme SET is_derived = (lexeme_id = ANY(%s)) WHERE lang_id = %s",
        ([lexeme_id for lexeme_id, _ in ids], lang_id),
    )
    return stale


def load_grammar(cur, lang_id: int, rules: list[GrammarRuleRecord]) -> int:
    """Upsert rules by (lang_id, rule_key); delete rules not produced this run. Returns stale count."""
    execute_values(
        cur,
        """INSERT INTO grammar_rule (lang_id, rule_key, kind, concept_tags, doc, source_hash) VALUES %s
           ON CONFLICT (lang_id, rule_key) DO UPDATE SET
               kind = EXCLUDED.kind, concept_tags = EXCLUDED.concept_tags,
               doc = EXCLUDED.doc, source_hash = EXCLUDED.source_hash""",
        [(lang_id, r.rule_key, r.kind, r.concept_tags, Json(r.doc), r.source_hash) for r in rules],
        template="(%s, %s, %s, %s::text[], %s, %s)",
        page_size=1000,
    )
    cur.execute("DELETE FROM grammar_rule WHERE lang_id = %s AND NOT (rule_key = ANY(%s))", (lang_id, [r.rule_key for r in rules]))
    return cur.rowcount
