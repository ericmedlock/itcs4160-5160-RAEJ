-- Gold layer: AI-ready tables produced by the Spark job (app/pipeline/gold_spark.py)
-- and loaded by app/pipeline/load_gold.py. Replaced per language on every pipeline run.
CREATE SCHEMA IF NOT EXISTS gold;

-- One embedding document per sense.
CREATE TABLE IF NOT EXISTS gold.sense_doc (
    sense_id     BIGINT PRIMARY KEY REFERENCES sense(sense_id) ON DELETE CASCADE,
    lexeme_id    BIGINT NOT NULL,
    lang_id      SMALLINT NOT NULL REFERENCES lang(lang_id) ON DELETE CASCADE,
    embed_text   TEXT NOT NULL,              -- 'verb: grasp (understand, comprehend, fathom)'
    embed_hash   TEXT NOT NULL               -- md5(embed_text): the embed job re-embeds when it changes
);
CREATE INDEX IF NOT EXISTS gold_sense_doc_lang_idx ON gold.sense_doc (lang_id);

-- English gloss -> candidate words, most specific (fewest senses) first.
CREATE TABLE IF NOT EXISTS gold.gloss_lookup (
    lang_id      SMALLINT NOT NULL REFERENCES lang(lang_id) ON DELETE CASCADE,
    gloss_norm   TEXT NOT NULL,
    rank         INTEGER NOT NULL,
    lexeme_id    BIGINT NOT NULL,
    sense_id     BIGINT NOT NULL,
    spelling     TEXT NOT NULL,
    pos_code     TEXT NOT NULL,
    sense_count  SMALLINT NOT NULL,
    qualifier    TEXT,
    PRIMARY KEY (lang_id, gloss_norm, rank)
);

-- Concept tag -> prompt-ready rule text (spelling and IPA forms).
CREATE TABLE IF NOT EXISTS gold.grammar_snippet (
    lang_id      SMALLINT NOT NULL REFERENCES lang(lang_id) ON DELETE CASCADE,
    concept_tag  TEXT NOT NULL,
    rule_keys    TEXT[] NOT NULL,
    snippet      TEXT NOT NULL,
    PRIMARY KEY (lang_id, concept_tag)
);

CREATE TABLE IF NOT EXISTS gold.lexicon_stats (
    lang_id         SMALLINT NOT NULL REFERENCES lang(lang_id) ON DELETE CASCADE,
    pos_code        TEXT NOT NULL,
    polysemy_bucket TEXT NOT NULL,
    lexemes         INTEGER NOT NULL,
    senses          INTEGER NOT NULL,
    avg_senses      NUMERIC(6, 2) NOT NULL,
    PRIMARY KEY (lang_id, pos_code, polysemy_bucket)
);
