-- OPTIONAL star schema for translation/evaluation analytics (Sprint 2 objective,
-- populated from Sprint 3 once the evaluation harness runs).
-- Apply AFTER db/postgres_schema.sql (fact_translation references lang).
-- Idempotent: safe to run repeatedly.
CREATE TABLE IF NOT EXISTS dim_model (
    model_id     SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    provider     TEXT NOT NULL CONSTRAINT dim_model_provider_check CHECK (provider IN ('lmstudio','ollama','openai')),
    model_name   TEXT NOT NULL,                     -- 'qwen3.5-9b', 'gpt-4o-mini'
    UNIQUE (provider, model_name)
);
-- Upgrade path for databases created before 'ollama' was allowed (Gate 2): re-create the CHECK. No data change.
ALTER TABLE dim_model DROP CONSTRAINT IF EXISTS dim_model_provider_check;
ALTER TABLE dim_model ADD CONSTRAINT dim_model_provider_check CHECK (provider IN ('lmstudio','ollama','openai'));
CREATE TABLE IF NOT EXISTS dim_prompt (
    prompt_id     SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version       TEXT NOT NULL UNIQUE,             -- 'v1-llm-only'
    template_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS dim_date (
    date_key     INTEGER PRIMARY KEY,               -- 20261010
    day          DATE NOT NULL UNIQUE,
    year         SMALLINT NOT NULL,
    month        SMALLINT NOT NULL,
    iso_week     SMALLINT NOT NULL
);
-- One row per evaluation run (run_eval / gold_eval). App requests have no run (run_id NULL).
CREATE TABLE IF NOT EXISTS dim_run (
    run_id         INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tag            TEXT NOT NULL UNIQUE,            -- '--tag' of the run, e.g. 'gold_full_ollama'
    suite          TEXT NOT NULL CHECK (suite IN ('standard','gold')),
    context_length INTEGER,                         -- the model's context window for the run (num_ctx), if known
    settings       JSONB NOT NULL DEFAULT '{}'::jsonb, -- request settings (think, temperature, seed, ...)
    started_at     TIMESTAMPTZ NOT NULL DEFAULT now()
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
-- Evaluation fields (schema change approved by Eric, 2026-10-15). Nullable: app requests leave most of them empty.
ALTER TABLE fact_translation
    ADD COLUMN IF NOT EXISTS run_id         INTEGER REFERENCES dim_run(run_id),
    ADD COLUMN IF NOT EXISTS context_mode   TEXT,     -- rag | no_retrieval | full_context (whole dictionary in the prompt)
    ADD COLUMN IF NOT EXISTS item_id        TEXT,     -- test item: s01, gs-001, an E2 gloss
    ADD COLUMN IF NOT EXISTS reference_text TEXT,     -- the known correct answer (gold set)
    ADD COLUMN IF NOT EXISTS exact_match    BOOLEAN,  -- output = reference (normalized)
    ADD COLUMN IF NOT EXISTS similarity     REAL,     -- output vs reference, 0..1
    ADD COLUMN IF NOT EXISTS validity       REAL,     -- YV: share of target-language words that are real words
    ADD COLUMN IF NOT EXISTS status         TEXT;     -- OK | ERROR | CONTEXT_OVERFLOW | REASONING_EXHAUSTED
-- Upgrade path: rows written before context_mode existed.
UPDATE fact_translation SET context_mode = CASE WHEN retrieval_enabled THEN 'rag' ELSE 'no_retrieval' END WHERE context_mode IS NULL;
ALTER TABLE fact_translation DROP CONSTRAINT IF EXISTS fact_translation_context_mode_check;
ALTER TABLE fact_translation ADD CONSTRAINT fact_translation_context_mode_check
    CHECK (context_mode IN ('rag','no_retrieval','full_context'));
CREATE INDEX IF NOT EXISTS fact_translation_run_idx ON fact_translation (run_id);
