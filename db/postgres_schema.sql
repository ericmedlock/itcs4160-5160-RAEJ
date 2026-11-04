-- RAEJ schema (proposed, Sprint 2)
-- One Postgres 16 database: relational lexicon + JSONB grammar + pgvector index.
-- Language-agnostic: every language-owned row hangs off lang.lang_id.
-- Idempotent: safe to run repeatedly (IF NOT EXISTS everywhere).

CREATE EXTENSION IF NOT EXISTS vector;

-- ---------------------------------------------------------------- languages
CREATE TABLE IF NOT EXISTS lang (
    lang_id      SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code         TEXT NOT NULL UNIQUE,              -- 'yopowi'
    name         TEXT NOT NULL,                     -- 'Yopowi'
    source_meta  JSONB NOT NULL DEFAULT '{}'::jsonb, -- source files, hashes, ingest time
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ------------------------------------------------- part-of-speech lookup
CREATE TABLE IF NOT EXISTS pos (
    pos_code     TEXT PRIMARY KEY,                  -- 'n', 'v', 'adj' ...
    label        TEXT NOT NULL,                     -- 'noun'
    open_class   BOOLEAN NOT NULL                   -- n/v/adj/adv = true
);

-- ------------------------------------------------------------- lexicon
-- One row per dictionary entry (Yopowi: 3,015).
CREATE TABLE IF NOT EXISTS lexeme (
    lexeme_id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    lang_id           SMALLINT NOT NULL REFERENCES lang(lang_id) ON DELETE CASCADE,
    spelling          TEXT NOT NULL,                -- 'kult'
    ipa               TEXT NOT NULL,                -- 'kult' (no slashes, Unicode NFC)
    pos_code          TEXT NOT NULL REFERENCES pos(pos_code),
    raw_english       TEXT NOT NULL,                -- original gloss string, kept for audit
    sense_count       SMALLINT NOT NULL CHECK (sense_count >= 1),
    is_polysemous_hub BOOLEAN GENERATED ALWAYS AS (sense_count >= 10) STORED,
    is_derived        BOOLEAN NOT NULL DEFAULT false,
    source            TEXT NOT NULL DEFAULT 'vulgar'
                      CHECK (source IN ('vulgar', 'supplement')),  -- 'supplement' = team-added word
                                                       -- (e.g. some/these/those), not from Vulgar Lang
    source_row_hash   TEXT NOT NULL,                -- sha1 of the raw source row
    UNIQUE (lang_id, source_row_hash)
);
CREATE INDEX IF NOT EXISTS lexeme_spelling_idx ON lexeme (lang_id, spelling);
CREATE INDEX IF NOT EXISTS lexeme_ipa_idx      ON lexeme (lang_id, ipa);
CREATE INDEX IF NOT EXISTS lexeme_pos_idx      ON lexeme (lang_id, pos_code);

-- Upgrade path for databases created before lexeme.source existed
-- (CREATE TABLE IF NOT EXISTS does not add new columns). No-op on fresh DBs.
ALTER TABLE lexeme ADD COLUMN IF NOT EXISTS source TEXT NOT NULL DEFAULT 'vulgar'
    CHECK (source IN ('vulgar', 'supplement'));

-- One row per English meaning (Yopowi: 4,402; kult alone has 29).
CREATE TABLE IF NOT EXISTS sense (
    sense_id     BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    lexeme_id    BIGINT NOT NULL REFERENCES lexeme(lexeme_id) ON DELETE CASCADE,
    sense_order  SMALLINT NOT NULL,                 -- position in the source list (1-based)
    gloss        TEXT NOT NULL,                     -- as written: 'button (pushbutton)'
    gloss_norm   TEXT NOT NULL,                     -- lookup key: 'button'
    qualifier    TEXT,                              -- 'pushbutton'
    UNIQUE (lexeme_id, sense_order)
);
CREATE INDEX IF NOT EXISTS sense_gloss_norm_idx ON sense (gloss_norm);

-- How derived words were built (Yopowi: 353 recipes in the .vulgar file,
-- covering 347 lexemes after removing 3 duplicate and 3 conflicting recipe lines).
CREATE TABLE IF NOT EXISTS derivation (
    derivation_id     BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    derived_lexeme_id BIGINT NOT NULL REFERENCES lexeme(lexeme_id) ON DELETE CASCADE,
    english_head      TEXT NOT NULL,                -- 'lawyer'
    recipe            TEXT NOT NULL,                -- 'law-DOER' (raw, for audit)
    UNIQUE (derived_lexeme_id, english_head)
);
-- Each recipe as ordered parts: a base word or an affix.
--   lawyer   = law-DOER       -> (1, base, 'law')   (2, affix, 'DOER')
--   midnight = night middle   -> (1, base, 'night') (2, base, 'middle')
CREATE TABLE IF NOT EXISTS derivation_part (
    derivation_id     BIGINT NOT NULL REFERENCES derivation(derivation_id) ON DELETE CASCADE,
    part_order        SMALLINT NOT NULL,
    part_kind         TEXT NOT NULL CHECK (part_kind IN ('base', 'affix')),
    base_lexeme_id    BIGINT REFERENCES lexeme(lexeme_id),  -- NULL for affixes or unresolved bases
    ref_text          TEXT NOT NULL,                -- raw token: 'cook:v', 'DOER'
    PRIMARY KEY (derivation_id, part_order),
    CHECK (part_kind = 'base' OR base_lexeme_id IS NULL)
);

-- ------------------------------------------------------------- grammar
-- One JSONB document per rule; replaces the MongoDB grammar store.
-- Queried with SQL at request time by app/services/grammar_service.py
-- (no in-memory registry or startup cache).
CREATE TABLE IF NOT EXISTS grammar_rule (
    rule_id      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    lang_id      SMALLINT NOT NULL REFERENCES lang(lang_id) ON DELETE CASCADE,
    rule_key     TEXT NOT NULL,                     -- 'VERB.PAST.1SG', 'DER.DOER'
    kind         TEXT NOT NULL CHECK (kind IN
                   ('typology','orthography','affix','particle',
                    'pronoun_set','possessive_set','collision','convention')),
    concept_tags TEXT[] NOT NULL DEFAULT '{}',      -- {'verb','past','1sg'}
    doc          JSONB NOT NULL,                    -- the rule body (allomorphs, tables, notes)
    source_hash  TEXT NOT NULL,
    UNIQUE (lang_id, rule_key)
);
-- Upgrade path for databases created before kind 'convention' existed
-- (team-supplied conventions, SCRUM-122). Re-creates the same constraint on fresh DBs.
ALTER TABLE grammar_rule DROP CONSTRAINT IF EXISTS grammar_rule_kind_check;
ALTER TABLE grammar_rule ADD CONSTRAINT grammar_rule_kind_check CHECK (kind IN
    ('typology','orthography','affix','particle',
     'pronoun_set','possessive_set','collision','convention'));
CREATE INDEX IF NOT EXISTS grammar_rule_tags_idx ON grammar_rule USING GIN (concept_tags);
CREATE INDEX IF NOT EXISTS grammar_rule_doc_idx  ON grammar_rule USING GIN (doc jsonb_path_ops);

-- ------------------------------------------------------------- vectors
-- One vector per SENSE, never per lexeme. Embedding model: Nomic Embed
-- (nomic-embed-text-v1.5, 768 dimensions), served by LM Studio.
CREATE TABLE IF NOT EXISTS sense_embedding (
    sense_id     BIGINT NOT NULL REFERENCES sense(sense_id) ON DELETE CASCADE,
    model        TEXT NOT NULL,                     -- embedding model id
    embed_text   TEXT NOT NULL,                     -- 'verb: grasp (understand, comprehend, fathom)'
    embedding    vector(768) NOT NULL,
    PRIMARY KEY (sense_id, model)
);
CREATE INDEX IF NOT EXISTS sense_embedding_hnsw_idx
    ON sense_embedding USING hnsw (embedding vector_cosine_ops);

-- --------------------------------------------------- convenience view
-- English -> target-language candidates, most specific word first.
CREATE OR REPLACE VIEW v_gloss_candidates AS
SELECT l.code            AS lang_code,
       s.gloss_norm,
       s.qualifier,
       x.lexeme_id,
       x.spelling,
       x.ipa,
       x.pos_code,
       x.sense_count,
       x.is_polysemous_hub,
       s.sense_id,
       x.source                  -- added last so CREATE OR REPLACE works on existing DBs
FROM sense s
JOIN lexeme x ON x.lexeme_id = s.lexeme_id
JOIN lang   l ON l.lang_id   = x.lang_id;
