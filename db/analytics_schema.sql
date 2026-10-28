-- OPTIONAL star schema for translation/evaluation analytics (Sprint 2 objective,
-- populated from Sprint 3 once the evaluation harness runs).
-- Apply AFTER db/postgres_schema.sql (fact_translation references lang).
-- Idempotent: safe to run repeatedly.
CREATE TABLE IF NOT EXISTS dim_model (
    model_id     SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    provider     TEXT NOT NULL CHECK (provider IN ('lmstudio','ollama','openai')),
    model_name   TEXT NOT NULL,                     -- 'qwen3.5-9b', 'gpt-4o-mini'
    UNIQUE (provider, model_name)
);
CREATE TABLE IF NOT EXISTS dim_prompt (
    prompt_id     SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version       TEXT NOT NULL,                    -- 'v1', 'v2'
    template_hash TEXT NOT NULL,                    -- a changed template is a new row
    UNIQUE (version, template_hash)
);
-- CREATE TABLE IF NOT EXISTS doesn't change a table that already exists, so
-- these bring an older database up to date (and are no-ops on a new one).
ALTER TABLE dim_model DROP CONSTRAINT IF EXISTS dim_model_provider_check;
ALTER TABLE dim_model ADD CONSTRAINT dim_model_provider_check
    CHECK (provider IN ('lmstudio','ollama','openai'));
ALTER TABLE dim_prompt DROP CONSTRAINT IF EXISTS dim_prompt_version_key;
ALTER TABLE dim_prompt DROP CONSTRAINT IF EXISTS dim_prompt_version_template_hash_key;
ALTER TABLE dim_prompt ADD CONSTRAINT dim_prompt_version_template_hash_key
    UNIQUE (version, template_hash);
CREATE TABLE IF NOT EXISTS dim_date (
    date_key     INTEGER PRIMARY KEY,               -- 20261010
    day          DATE NOT NULL UNIQUE,
    year         SMALLINT NOT NULL,
    month        SMALLINT NOT NULL,
    iso_week     SMALLINT NOT NULL
);
-- lang (from the core schema) is reused as the language dimension.
CREATE TABLE IF NOT EXISTS fact_translation (
    translation_id    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date_key          INTEGER  NOT NULL REFERENCES dim_date(date_key),
    lang_id           SMALLINT NOT NULL REFERENCES lang(lang_id),
    model_id          SMALLINT NOT NULL REFERENCES dim_model(model_id),
    prompt_id         SMALLINT NOT NULL REFERENCES dim_prompt(prompt_id),
    direction         TEXT NOT NULL CHECK (direction IN ('en_to_target','target_to_en')),
    retrieval_enabled BOOLEAN NOT NULL,             -- E1 on/off
    source_text       TEXT NOT NULL,
    output_text       TEXT,
    latency_ms        INTEGER,
    tokens_in         INTEGER,
    tokens_out        INTEGER,
    oov_count         SMALLINT,                     -- words that hit the fallback path
    e2_accuracy       REAL,                         -- held-out word accuracy, when scored
    e3_roundtrip      REAL                          -- round-trip similarity, when scored
);
