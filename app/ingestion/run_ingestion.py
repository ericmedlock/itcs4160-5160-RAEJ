"""
Orchestrates the full build-time ingestion pipeline:

  1. parse_dictionary.parse_dictionary_source  -> Dictionary DB (Postgres)
  2. parse_grammar.parse_grammar_source         -> Grammar DB (Postgres JSONB)
  3. embed_and_index.embed_and_index            -> Vector DB (pgvector)

Idempotent and language-agnostic: run with `python -m app.ingestion.run_ingestion`.
"""


def run(language: str) -> None:
    """Run the full ingestion pipeline for a single target language.

    Args:
        language: the target language code to ingest source materials for.
    """
    raise NotImplementedError


if __name__ == "__main__":
    raise NotImplementedError("TODO: parse CLI args (e.g. --language) and call run()")
