"""Load dictionary words, derivations, and grammar into Postgres."""

import argparse
import hashlib
import json
from pathlib import Path

from psycopg2.extras import Json
from app.models.schemas import GrammarRule

from db.init_db import connect

from app.models.schemas import SenseRecord

from app.ingestion.load import (
    upsert_lang,
    load_lexicon,
    load_derivations,
    load_grammar,
)

from app.ingestion.parse_dictionary import (
    parse_dictionary_source,
    parse_derivations,
    prepare_supplement,
)

from app.ingestion.parse_grammar import (
    parse_grammar_source,
    compute_collisions,
)

def run(
    lang_code: str,
    lang_name: str,
    dictionary_path: Path,
    vulgar_path: Path,
    supplement_path: Path | None = None,
) -> dict[str, object]:
    """Run ingestion in one transaction."""

    dictionary_path = Path(dictionary_path)
    vulgar_path = Path(vulgar_path)

    dictionary = parse_dictionary_source(dictionary_path, lang_code)
    # Prepare the dictionary before opening a database connection.

    supplement = None
    warnings: list[str] = []
    source_files = [dictionary_path, vulgar_path]

    if supplement_path is not None:
        supplement_path = Path(supplement_path)

        if supplement_path.is_file():
            supplement, supplement_warnings = prepare_supplement(
                parse_dictionary_source(supplement_path, lang_code),
                dictionary,
            )
            warnings.extend(supplement_warnings)
            source_files.append(supplement_path)
        # An omitted or missing supplement is skipped.

    with vulgar_path.open(encoding="utf-8-sig") as file:
        vulgar_version = json.load(file).get("version")

    file_hashes = {
        str(path): hashlib.sha1(path.read_bytes()).hexdigest()
        for path in source_files
    }
    # Record fingerprints of the complete source files.

    conn = connect()
    # Open the configured database without initializing or dropping tables.

    try:
        with conn:
            # Commit everything on success.
            # Roll everything back if any step raises an exception.

            lang_id = upsert_lang(conn, lang_code, lang_name)

            dictionary_report = load_lexicon(
                conn,
                lang_id,
                dictionary,
                source="vulgar",
            )

            supplement_report = None

            if supplement is not None:
                supplement_report = load_lexicon(
                    conn,
                    lang_id,
                    supplement,
                    source="supplement",
                )

            derivations, derivation_warnings = parse_derivations(
                vulgar_path,
                dictionary_report["words"],
            )

            warnings.extend(derivation_warnings)

            derivation_report = load_derivations(
                conn,
                lang_id,
                derivations,
            )

            grammar_rules = parse_grammar_source(
                vulgar_path,
                lang_code,
                lang_name,
            )
            # Read the directly sourced grammar rules.

            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        x.lexeme_id,
                        x.spelling,
                        x.ipa,
                        s.sense_order,
                        s.gloss,
                        s.gloss_norm,
                        s.qualifier
                    FROM lexeme AS x
                    JOIN sense AS s ON s.lexeme_id = x.lexeme_id
                    WHERE x.lang_id = %s
                    ORDER BY x.lexeme_id, s.sense_order
                    """,
                    (lang_id,),
                )
                stored_senses = cursor.fetchall()
                # Include all stored words for this language.
                # This also includes any supplement entries.

            collision_words = {}

            for (
                lexeme_id,
                spelling,
                ipa,
                sense_order,
                gloss,
                gloss_norm,
                qualifier,
            ) in stored_senses:
                if lexeme_id not in collision_words:
                    collision_words[lexeme_id] = {
                        "spelling": spelling,
                        "ipa": ipa,
                        "senses": [],
                    }
                    # Start one group for each dictionary word.

                collision_words[lexeme_id]["senses"].append(
                    SenseRecord(
                        sense_order=sense_order,
                        gloss=gloss,
                        gloss_norm=gloss_norm,
                        qualifier=qualifier,
                    )
                )
                # Attach this meaning to its word.

            grammar_rules.extend(
                compute_collisions(
                    grammar_rules,
                    list(collision_words.values()),
                )
            )
            # Add rules for affix forms that are also dictionary words.

            grammar_count = load_grammar(
                conn,
                lang_id,
                grammar_rules,
            )
            # Save the complete grammar rule set.

            metadata = {
                "files": [str(path) for path in source_files],
                "file_sha1": file_hashes,
                "vulgar_version": vulgar_version,
            }

            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE lang
                    SET source_meta = %s::jsonb ||
                        jsonb_build_object('ingested_at', now())
                    WHERE lang_id = %s
                      AND (source_meta - 'ingested_at')
                          IS DISTINCT FROM %s::jsonb
                    """,
                    (Json(metadata), lang_id, Json(metadata)),
                )
                # Preserve the timestamp when source metadata is unchanged.

                cursor.execute(
                    """
                    SELECT
                        count(*) FILTER (WHERE source = 'vulgar'),
                        count(*) FILTER (WHERE source = 'supplement'),
                        count(*) FILTER (WHERE pos_code = 'num'),
                        count(*) FILTER (WHERE is_derived)
                    FROM lexeme
                    WHERE lang_id = %s
                    """,
                    (lang_id,),
                )

                (
                    vulgar_count,
                    supplement_count,
                    num_count,
                    derived_count,
                ) = cursor.fetchone()

                cursor.execute(
                    """
                    SELECT count(*)
                    FROM sense AS s
                    JOIN lexeme AS x ON x.lexeme_id = s.lexeme_id
                    WHERE x.lang_id = %s
                    """,
                    (lang_id,),
                )
                sense_count = cursor.fetchone()[0]

            report = {
                "language": lang_code,
                "vulgar_lexemes": vulgar_count,
                "supplement_lexemes": supplement_count,
                "senses": sense_count,
                "num_lexemes": num_count,
                "derived_lexemes": derived_count,
                **derivation_report,
                "grammar_rules": grammar_count,
                "removed_lexemes": dictionary_report["removed"] + (
                    supplement_report["removed"]
                    if supplement_report is not None else 0
                ),
                "warnings": warnings,
            }

        return report
        # Return after the transaction commits successfully.

    finally:
        conn.close()

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Load dictionary words, derivations, and grammar."
    )

    parser.add_argument("--lang-code", required=True)
    parser.add_argument("--lang-name", required=True)
    parser.add_argument("--dictionary", required=True, type=Path)
    parser.add_argument("--vulgar", required=True, type=Path)
    parser.add_argument("--supplement", type=Path)
    parser.add_argument("--supplement", type=Path)

    # Add an optional embedding step after dictionary and grammar ingestion.
    parser.add_argument(
        "--embed",
        action="store_true",
        help="Generate embeddings after dictionary and grammar ingestion finishes.",
    )

    args = parser.parse_args()

    report = run(
        lang_code=args.lang_code,
        lang_name=args.lang_name,
        dictionary_path=args.dictionary,
        vulgar_path=args.vulgar,
        supplement_path=args.supplement,
    )

    if args.embed:
    # The existing ingestion run has finished and committed.
    # Embeddings use a separate connection so each vector batch can commit.
    #
    # Use an alias because this file already defines a function named run.
        from app.ingestion.run_embeddings import run as run_embedding_job

        report["embeddings"] = run_embedding_job(
            args.lang_code,
        )

    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()