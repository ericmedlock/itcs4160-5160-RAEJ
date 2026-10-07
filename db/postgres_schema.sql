-- Placeholder schema for the Dictionary DB and Vector DB (Postgres + pgvector).
-- TODO: finalize column types/constraints once real dictionary source
-- material has been reviewed. Language-agnostic: no language-specific
-- columns or tables.

CREATE EXTENSION IF NOT EXISTS vector;

-- Core dictionary entries: word, gloss, part of speech, romanization.
CREATE TABLE IF NOT EXISTS dictionary (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lang            TEXT NOT NULL,
    word            TEXT NOT NULL,
    gloss           TEXT NOT NULL,
    part_of_speech  TEXT,
    romanization    TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Per-language gloss variants/synonyms, if a dictionary entry has more
-- than one English gloss.
CREATE TABLE IF NOT EXISTS language_glosses (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dictionary_id   UUID NOT NULL REFERENCES dictionary(id) ON DELETE CASCADE,
    gloss_text      TEXT NOT NULL
);

-- Embeddings for dictionary glosses, linked back to dictionary by ID.
-- TODO: pick embedding dimension to match the chosen embedding model.
CREATE TABLE IF NOT EXISTS dict_2_gloss (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dictionary_id   UUID NOT NULL REFERENCES dictionary(id) ON DELETE CASCADE,
    embedding       VECTOR(768)
);
