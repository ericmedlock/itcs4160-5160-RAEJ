from app.models.schemas import LexemeRecord, GrammarRule
from psycopg2.extras import Json


def upsert_lang(conn, code: str, name: str) -> int:
    """Create or update a language and return its database ID."""

    with conn.cursor() as cursor:
        # A cursor lets us execute SQL through the supplied connection.

        cursor.execute(
            """
            INSERT INTO lang (code, name)
            VALUES (%s, %s)
            ON CONFLICT (code)
            DO UPDATE SET name = EXCLUDED.name
            RETURNING lang_id
            """,
            (code, name),
        )
        # Insert the language if it is new.
        # If its code already exists, update its name instead.
        # RETURNING gives us the ID in either case.
        # Values are passed separately through %s placeholders.

        return cursor.fetchone()[0]
        # fetchone() gets the returned row, such as (1,).
        # [0] takes the ID from that row.


def load_lexicon(
    conn,
    lang_id: int,
    entries: list[LexemeRecord],
    source: str = "vulgar",
) -> dict[str, object]:
    """Load one language's dictionary or supplement without duplicates."""

    if source not in {"vulgar", "supplement"}:
        raise ValueError(f"Unsupported source: {source!r}")
    # Only the two source values permitted by the SQL schema are allowed.

    loaded_words: list[dict[str, object]] = []
    # Collect the words with their assigned IDs for later derivation parsing.

    hashes: list[str] = []
    # Remember which source rows were present in this run.
    # We use these fingerprints to identify stale dictionary entries.

    sense_total = 0

    with conn.cursor() as cursor:
        for entry in entries:
            # Process one prepared dictionary word at a time.

            cursor.execute(
                """
                INSERT INTO lexeme (
                    lang_id,
                    spelling,
                    ipa,
                    pos_code,
                    raw_english,
                    sense_count,
                    source,
                    source_row_hash
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (lang_id, source_row_hash)
                DO UPDATE SET
                    spelling = EXCLUDED.spelling,
                    ipa = EXCLUDED.ipa,
                    pos_code = EXCLUDED.pos_code,
                    raw_english = EXCLUDED.raw_english,
                    sense_count = EXCLUDED.sense_count
                RETURNING lexeme_id
                """,
                (
                    lang_id,
                    entry.spelling,
                    entry.ipa,
                    entry.pos_code,
                    entry.raw_english,
                    entry.sense_count,
                    source,
                    entry.source_row_hash,
                ),
            )
            # Insert a new word, or update the matching source row.
            # Matching uses the language ID and row fingerprint.
            # We do not merge words merely because their spelling matches.
            # Postgres calculates is_polysemous_hub automatically.

            lexeme_id = cursor.fetchone()[0]
            # Capture this word's database ID.
            # Its meanings will use this ID to identify their parent word.

            for sense in entry.senses:
                cursor.execute(
                    """
                    INSERT INTO sense (
                        lexeme_id,
                        sense_order,
                        gloss,
                        gloss_norm,
                        qualifier
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (lexeme_id, sense_order)
                    DO UPDATE SET
                        gloss = EXCLUDED.gloss,
                        gloss_norm = EXCLUDED.gloss_norm,
                        qualifier = EXCLUDED.qualifier
                    """,
                    (
                        lexeme_id,
                        sense.sense_order,
                        sense.gloss,
                        sense.gloss_norm,
                        sense.qualifier,
                    ),
                )
                # Save one meaning attached to this word.
                # If that meaning's position already exists, update it.
                # This prevents duplicate meanings on a second run.

                sense_total += 1

            cursor.execute(
                """
                DELETE FROM sense
                WHERE lexeme_id = %s
                  AND sense_order > %s
                """,
                (lexeme_id, entry.sense_count),
            )
            # Remove any old meanings beyond the current meaning count.
            # Section 5.5 requires this cleanup.

            hashes.append(entry.source_row_hash)
            # Mark this word's fingerprint as present in the current file.

            loaded_words.append(
                {
                    "lexeme_id": lexeme_id,
                    "spelling": entry.spelling,
                    "ipa": entry.ipa,
                    "pos_code": entry.pos_code,
                    "senses": entry.senses,
                }
            )
            # Keep the ID, pronunciation, POS, and meanings together.
            # Derivation matching will need these values.

        cursor.execute(
            """
            DELETE FROM lexeme
            WHERE lang_id = %s
              AND source = %s
              AND NOT (source_row_hash = ANY(%s::text[]))
            """,
            (lang_id, source, hashes),
        )
        # Remove entries absent from this source's current file.
        # Restricting by source protects supplement words when loading
        # the vulgar dictionary, and vice versa.
        # Related senses are removed automatically by ON DELETE CASCADE.

        removed = cursor.rowcount
        # Record how many stale words were deleted.

    return {
        "lexemes": len(loaded_words),
        "senses": sense_total,
        "removed": removed,
        "words": loaded_words,
    }
    # Return counts plus the words needed for derivation matching.

def load_derivations(
    conn,
    lang_id: int,
    derivations: list[dict[str, object]],
    ) -> dict[str, int]:
    # Save selected recipes and their ordered pieces.

    kept_ids: list[int] = []
    part_total = 0

    with conn.cursor() as cursor:
        for record in derivations:
            cursor.execute(
                """
                INSERT INTO derivation (
                    derived_lexeme_id, english_head, recipe
                )
                VALUES (%s, %s, %s)
                ON CONFLICT (derived_lexeme_id, english_head)
                DO UPDATE SET recipe = EXCLUDED.recipe
                RETURNING derivation_id
                """,
                (
                    record["derived_lexeme_id"],
                    record["english_head"],
                    record["recipe"],
                ),
            )
            # Save a new recipe or update the existing matching recipe.

            derivation_id = cursor.fetchone()[0]
            kept_ids.append(derivation_id)

            cursor.execute(
                "DELETE FROM derivation_part WHERE derivation_id = %s",
                (derivation_id,),
            )
            # Section 6.7 says to replace the recipe's parts.
            # Deleting them first prevents duplicate positions.

            for part in record["parts"]:
                cursor.execute(
                    """
                    INSERT INTO derivation_part (
                        derivation_id,
                        part_order,
                        part_kind,
                        base_lexeme_id,
                        ref_text
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (
                        derivation_id,
                        part["part_order"],
                        part["part_kind"],
                        part["base_lexeme_id"],
                        part["ref_text"],
                    ),
                )
                # Save each base or affix in its original order.

                part_total += 1

        cursor.execute(
            """
            DELETE FROM derivation AS d
            USING lexeme AS x
            WHERE d.derived_lexeme_id = x.lexeme_id
              AND x.lang_id = %s
              AND x.source = 'vulgar'
              AND NOT (d.derivation_id = ANY(%s::bigint[]))
            """,
            (lang_id, kept_ids),
        )
        # Remove obsolete vulgar recipes absent from this run.
        # Do not remove another language's recipes or supplement recipes.

        cursor.execute(
            """
            UPDATE lexeme AS x
            SET is_derived = EXISTS (
                SELECT 1
                FROM derivation AS d
                WHERE d.derived_lexeme_id = x.lexeme_id
            )
            WHERE x.lang_id = %s
            """,
            (lang_id,),
        )
        # Mark words with stored recipes as derived.
        # Also clear the flag when a word no longer has a recipe.

    return {
        "derivations": len(derivations),
        "derivation_parts": part_total,
    }

def load_grammar(
    conn,
    lang_id: int,
    rules: list[GrammarRule],
) -> int:
    """Save the complete rule set for one language."""

    keys = [rule.rule_key for rule in rules]

    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate grammar rule keys were produced.")

    with conn.cursor() as cursor:
        for rule in rules:
            cursor.execute(
                """
                INSERT INTO grammar_rule (
                    lang_id,
                    rule_key,
                    kind,
                    concept_tags,
                    doc,
                    source_hash
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (lang_id, rule_key)
                DO UPDATE SET
                    kind = EXCLUDED.kind,
                    concept_tags = EXCLUDED.concept_tags,
                    doc = EXCLUDED.doc,
                    source_hash = EXCLUDED.source_hash
                WHERE (
                    grammar_rule.kind,
                    grammar_rule.concept_tags,
                    grammar_rule.doc,
                    grammar_rule.source_hash
                ) IS DISTINCT FROM (
                    EXCLUDED.kind,
                    EXCLUDED.concept_tags,
                    EXCLUDED.doc,
                    EXCLUDED.source_hash
                )
                """,
                (
                    lang_id,
                    rule.rule_key,
                    rule.kind,
                    rule.concept_tags,
                    Json(rule.doc),
                    rule.source_hash,
                ),
            )
            # Insert new rules and update changed rules.
            # Leave identical rules untouched.

        cursor.execute(
            """
            DELETE FROM grammar_rule
            WHERE lang_id = %s
              AND NOT (rule_key = ANY(%s::text[]))
              AND kind <> 'convention'
            """,
            (lang_id, keys),
        )
        # Remove rules no longer produced for this language.
        # Team conventions (load_conventions) are not parser output; keep them.

    return len(rules)
    # The runner handles committing or rolling back.