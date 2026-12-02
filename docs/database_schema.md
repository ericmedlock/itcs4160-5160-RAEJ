# RAEJ database schema

PostgreSQL 16 with the pgvector extension. The DDL is the source of truth:
[db/postgres_schema.sql](../db/postgres_schema.sql) (lexicon, grammar, vectors) and
[db/analytics_schema.sql](../db/analytics_schema.sql) (evaluation star schema).
Everything a language owns hangs off `lang.lang_id`, so a second language is new rows, not new tables.

## Lexicon, grammar and vectors

```mermaid
erDiagram
    lang ||--o{ lexeme : has
    lang ||--o{ grammar_rule : has
    pos ||--o{ lexeme : "part of speech"
    lexeme ||--o{ sense : "English meanings"
    sense ||--o{ sense_embedding : "one per embedding model"
    lexeme ||--o{ derivation : "derived word"
    derivation ||--o{ derivation_part : "base + affix parts"
    lexeme |o--o{ derivation_part : "base word"

    lang {
        smallint lang_id PK
        text code "yopowi"
        text name
        jsonb source_meta
    }
    pos {
        text pos_code PK "n, v, adj"
        text label
        boolean open_class
    }
    lexeme {
        bigint lexeme_id PK
        smallint lang_id FK
        text spelling
        text ipa
        text pos_code FK
        text raw_english
        smallint sense_count
        boolean is_derived
        text source "vulgar or supplement"
    }
    sense {
        bigint sense_id PK
        bigint lexeme_id FK
        smallint sense_order
        text gloss
        text gloss_norm "lookup key"
        text qualifier
    }
    sense_embedding {
        bigint sense_id FK
        text model
        text embed_text
        vector embedding "768-d, HNSW cosine"
    }
    derivation {
        bigint derivation_id PK
        bigint derived_lexeme_id FK
        text english_head "lawyer"
        text recipe "law-DOER"
    }
    derivation_part {
        bigint derivation_id FK
        smallint part_order
        text part_kind "base or affix"
        bigint base_lexeme_id FK
        text ref_text
    }
    grammar_rule {
        bigint rule_id PK
        smallint lang_id FK
        text rule_key "VERB.PAST.1SG"
        text kind
        text_array concept_tags "GIN"
        jsonb doc "GIN jsonb_path_ops"
    }
```

| Table | Holds | Yopowi rows |
|---|---|---:|
| `lexeme` | One dictionary entry: spelling, IPA, part of speech, raw English gloss, `source` (`vulgar` or `supplement`) | 3,037 |
| `sense` | One English meaning per row; `gloss_norm` is the exact-match lookup key | 4,424 |
| `sense_embedding` | One Nomic Embed v1.5 vector (768 dims) per sense and embedding model, HNSW cosine index | 4,424 per model |
| `derivation`, `derivation_part` | How derived words are built (`lawyer = law-DOER`) | 347 / 654 |
| `grammar_rule` | One JSONB document per rule; `kind` is typology, orthography, affix, particle, pronoun_set, possessive_set, collision or convention | 72 (68 + 4 team conventions) |
| `pos` | Part-of-speech lookup, seeded by `db/init_db.py` | 12 |

View `v_gloss_candidates` joins `sense`, `lexeme` and `lang`: the English → Yopowi candidate list.

Indexes that matter at runtime: B-tree on `lexeme (lang_id, spelling)` and `sense (gloss_norm)` for exact
lookups, HNSW on `sense_embedding.embedding` for vector search, GIN on `grammar_rule.concept_tags` and
`grammar_rule.doc` for rule selection. At 10× the data, retrieval time rose 4%
([system evaluation](../evaluation/results/sprint5/system_eval.md)).

## Evaluation logging (star schema)

```mermaid
erDiagram
    fact_translation }o--|| dim_date : date_key
    fact_translation }o--|| lang : lang_id
    fact_translation }o--|| dim_model : model_id
    fact_translation }o--|| dim_prompt : prompt_id

    fact_translation {
        bigint translation_id PK
        text direction "en_to_target or target_to_en"
        boolean retrieval_enabled "RAG vs full context"
        text source_text
        text output_text
        int latency_ms
        int tokens_in
        int tokens_out
        smallint oov_count
    }
    dim_model {
        smallint model_id PK
        text provider "lmstudio, ollama, openai"
        text model_name
    }
    dim_prompt {
        smallint prompt_id PK
        text version "v1, v2"
        text template_hash
    }
    dim_date {
        int date_key PK
        date day
    }
```

Every translation the app makes writes one `fact_translation` row; the evaluation scripts read them back.
The columns above are the main ones; see the DDL for all of them.
