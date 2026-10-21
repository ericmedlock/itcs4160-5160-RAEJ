# Lexical Translation & Search Pipeline

This document defines the resolution workflow for translating English tokens (lemmatized and tagged via spaCy) into target language lexemes against the PostgreSQL database schema. To balance speed, deterministic accuracy, and semantic flexibility, the system executes a **cascading fallback architecture**.

---

## 1. Database & Tagger Prerequisites

### Schema Migration Update

To support Plan C (fuzzy string matching), ensure the `pg_trgm` extension and its corresponding GIN index are added to `postgres_schema.sql` alongside `pgvector`:

```sql
-- Required extensions
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Trigram index on normalized English glosses
CREATE INDEX IF NOT EXISTS sense_gloss_norm_trgm_idx 
    ON sense USING gin (gloss_norm gin_trgm_ops);

```

### POS Code Normalization Mapping

spaCy generates Universal POS tags (`NOUN`, `VERB`, `ADJ`, etc.), whereas the database schema stores shortened lookup keys (`n`, `v`, `adj`, etc.) in the `pos` table. Input tokens must be mapped prior to executing database queries:

```python
SPACY_TO_POS_CODE = {
    "NOUN": "n",
    "VERB": "v",
    "ADJ": "adj",
    "ADV": "adv",
    "PRON": "pron",
    "DET": "det",
    "ADP": "prep",
    "CONJ": "conj",
    "CCONJ": "conj",
    "SCONJ": "conj",
    "INTJ": "int",
}

```

---

## 2. Architecture Overview

```
[English Input Token] 
         │
         ├──► Plan A: Exact Match (gloss_norm + pos_code)  ──(Match)──┐
         │                                                            │
         ├──► Plan B: POS-Relaxed Match (gloss_norm only) ──(Match)──┼─► [Enrich with `derivation` Metadata]
         │                                                            │
         ├──► Plan C: Fuzzy Trigram Search (pg_trgm)      ──(Match)──┤
         │                                                            │
         ├──► Plan D: Vector Embedding Search (HNSW)      ──(Match)──┘
         │
         ├──► Plan E: Synthetic Morphological Derivation  ──(Match)──► [Assemble via Affix Rules]
         │
         └──► Terminal Fallback                           ───────────► Return `<original_word>`

```

| Phase | Strategy | Database Index | Target Use Case | Latency |
| --- | --- | --- | --- | --- |
| **Plan A** | Exact Match (`gloss_norm` + `pos_code`) | B-tree (`sense_gloss_norm_idx`)

 | Direct lexical hits | $< 1\text{ms}$ |
| **Plan B** | POS-Relaxed Match (`gloss_norm`) | B-tree (`sense_gloss_norm_idx`)

 | POS tagger discrepancies | $< 1\text{ms}$ |
| **Plan C** | Fuzzy Trigram Search (`pg_trgm`) | GIN (`sense_gloss_norm_trgm_idx`) | Typos, hyphens, minor variations | $\approx 2\text{--}5\text{ms}$ |
| **Plan D** | Vector Similarity Search | HNSW (`sense_embedding_hnsw_idx`)

 | Near-synonyms & conceptual fallbacks | $\approx 5\text{--}15\text{ms}$ |
| **Plan E** | Synthetic Derivation | GIN (`grammar_rule_tags_idx`)

 | Dynamic compound/affix assembly | $\approx 1\text{--}3\text{ms}$ |
| **Terminal** | Passthrough Fallback | None | Unresolvable / Out-of-Vocabulary words | $< 0.1\text{ms}$ |

---

## 3. Detailed Fallback Execution Plan

### Plan A: Exact Match (`gloss_norm` + `pos_code`)

* **Objective:** Instantly resolve identical matches where both the English lemma and grammatical category match the dictionary entry.


* **Execution:** Query the `v_gloss_candidates` view using the normalized spaCy lemma, mapped `pos_code`, and language code.


* **Metadata Enrichment:** Perform a `LEFT JOIN` on the `derivation` table to inspect whether the matched lexeme is a derived word. If a recipe exists, attach the morphological metadata (`recipe`) to the resolution object.



```sql
SELECT 
    v.lexeme_id,
    v.spelling,
    v.ipa,
    v.pos_code,
    v.sense_id,
    v.gloss_norm,
    v.qualifier,
    d.recipe AS derivation_recipe
FROM v_gloss_candidates v
LEFT JOIN derivation d ON d.derived_lexeme_id = v.lexeme_id
WHERE v.lang_code = :lang_code
  AND v.gloss_norm = :spacy_lemma
  AND v.pos_code   = :mapped_pos_code;

```

---

### Plan B: POS-Relaxed Match (`gloss_norm` only)

* **Trigger:** Plan A returns zero records.
* **Objective:** Catch contextual POS discrepancies between the spaCy NLP tagger and the dictionary (e.g., spaCy tagging *cook* as `NOUN` in a sentence, while the dictionary indexes it primarily under `v`).


* **Execution:** Query `v_gloss_candidates` matching on `gloss_norm` and `lang_code` alone.


* **Metadata Enrichment:** Enrich any matching lexeme with `derivation` recipe metadata via a `LEFT JOIN`.



```sql
SELECT 
    v.lexeme_id,
    v.spelling,
    v.ipa,
    v.pos_code,
    v.sense_id,
    v.gloss_norm,
    v.qualifier,
    d.recipe AS derivation_recipe
FROM v_gloss_candidates v
LEFT JOIN derivation d ON d.derived_lexeme_id = v.lexeme_id
WHERE v.lang_code = :lang_code
  AND v.gloss_norm = :spacy_lemma;

```

---

### Plan C: Fuzzy Trigram Search (`pg_trgm`)

* **Trigger:** Plans A and B return zero records.
* **Objective:** Match spelling variants, hyphenated terms, unlemmatized plurals, or minor typos (e.g., matching `"push-button"` to `"pushbutton"`).
* **Execution:** Use PostgreSQL’s `pg_trgm` extension to evaluate the Jaccard similarity between trigram sets on `sense.gloss_norm`, filtering explicitly by target `lang_code`. Filter by a similarity threshold of $\ge 0.80$.



$$\text{Similarity}(A, B) = \frac{\vert{}T(A) \cap T(B)\vert{}}{\vert{}T(A) \cup T(B)\vert{}}$$

```sql
SELECT 
    v.lexeme_id,
    v.spelling,
    v.ipa,
    v.pos_code,
    s.gloss_norm,
    similarity(s.gloss_norm, :spacy_lemma) AS sim_score
FROM sense s
JOIN v_gloss_candidates v ON v.sense_id = s.sense_id
WHERE v.lang_code = :lang_code
  AND s.gloss_norm % :spacy_lemma
  AND similarity(s.gloss_norm, :spacy_lemma) >= 0.80
ORDER BY sim_score DESC
LIMIT 3;

```

---

### Plan D: Vector Embedding Search (`sense_embedding`)

* **Trigger:** Plan C returns zero records above the threshold.
* **Objective:** Perform semantic vector matching for conceptual equivalents or synonyms missing from the literal gloss strings (e.g., mapping `"automobile"` to `"car"`).
* **Execution:**
1. Generate a vector for the query formatted as `"{pos_label}: {spacy_lemma}"` using Nomic Embed (`nomic-embed-text-v1.5`).


2. Query `sense_embedding` joined with `lexeme` and `lang` to enforce language isolation.


3. Search using HNSW cosine distance (`<=>`), enforcing a minimum cosine similarity threshold ($\ge 0.78$) to prevent false semantic matches.





```sql
SELECT 
    s.sense_id,
    x.lexeme_id,
    x.spelling,
    x.ipa,
    s.gloss_norm,
    1 - (se.embedding <=> :query_vector) AS cosine_similarity
FROM sense_embedding se
JOIN sense s  ON s.sense_id = se.sense_id
JOIN lexeme x ON x.lexeme_id = s.lexeme_id
JOIN lang l   ON l.lang_id   = x.lang_id
WHERE l.code = :lang_code
  AND se.model = 'nomic-embed-text-v1.5'
  AND (1 - (se.embedding <=> :query_vector)) >= 0.78
ORDER BY se.embedding <=> :query_vector
LIMIT 3;

```

---

### Plan E: Synthetic Morphological Derivation

* **Trigger:** Plan D returns zero records above the semantic similarity threshold.
* **Objective:** Synthesize missing words dynamically if the target English word contains recognizable morphemes or affixes (e.g., un-derivable words or novel compounds like `"unclean"` or `"lawmaker"`).


* **Execution:**
1. Deconstruct the token using spaCy or explicit affix patterns (e.g., Base: `"clean"`, Affix: `"un-"`).
2. Recursively run Plans A–D on the extracted base root word to resolve the base target language lexeme.


3. Retrieve the corresponding affix rule from `grammar_rule` where `kind = 'affix'`.


4. Apply the affix rules stored in the `doc` JSONB column to construct a synthetic target language word.





---

### Terminal Fallback: Angle-Bracket Passthrough

* **Trigger:** Plans A through E fail to yield a valid translation or derivation.
* **Objective:** Preserve input sentence structure and signal to downstream processors or end users that the word is out-of-vocabulary (OOV).
* **Execution:** Format the raw English query token inside `<angle brackets>` (e.g., `<microscope>`, `<quantum>`).

---

## 4. End-to-End Orchestration Code

```python
def resolve_english_token(token, lang_code):
    """Translates a spaCy token into a target language lexeme using the 5-tier fallback cascade.

    Args:
        token: A spaCy Token object (containing token.lemma_, token.pos_,
          token.text).
        lang_code (str): Target language identifier in database.

    Returns:
        dict or str: Translation resolution object or fallback string.
    """
    spacy_lemma = token.lemma_.lower()
    raw_text = token.text
    spacy_pos = token.pos_

    # Normalize POS tag for database lookup
    mapped_pos_code = SPACY_TO_POS_CODE.get(spacy_pos, spacy_pos.lower())

    # --- Plan A: Exact Match (gloss_norm + pos_code) ---
    result = db.execute(PLAN_A_QUERY, {
        "lang_code": lang_code,
        "spacy_lemma": spacy_lemma,
        "mapped_pos_code": mapped_pos_code,
    }).fetchone()
    
    if result:
        return format_match_response(result, strategy="PLAN_A_EXACT")

    # --- Plan B: POS-Relaxed Match (gloss_norm only) ---
    result = db.execute(PLAN_B_QUERY, {
        "lang_code": lang_code,
        "spacy_lemma": spacy_lemma,
    }).fetchone()
    
    if result:
        return format_match_response(result, strategy="PLAN_B_RELAXED")

    # --- Plan C: Fuzzy Trigram Search ---
    result = db.execute(PLAN_C_QUERY, {
        "lang_code": lang_code,
        "spacy_lemma": spacy_lemma,
    }).fetchone()
    
    if result:
        return format_match_response(result, strategy="PLAN_C_TRIGRAM")

    # --- Plan D: Vector Embedding Search ---
    pos_label = POS_CODE_TO_LABEL.get(mapped_pos_code, spacy_pos.lower())
    embed_input = f"{pos_label}: {spacy_lemma}"
    query_vector = embedding_model.encode(embed_input)

    result = db.execute(PLAN_D_QUERY, {
        "lang_code": lang_code,
        "query_vector": query_vector,
    }).fetchone()
    
    if result:
        return format_match_response(result, strategy="PLAN_D_VECTOR")

    # --- Plan E: Synthetic Derivation ---
    synthetic_result = synthesize_morphology(raw_text, spacy_lemma, lang_code)
    if synthetic_result:
        return format_match_response(synthetic_result, strategy="PLAN_E_SYNTHETIC")

    # --- Terminal Fallback ---
    return f"<{raw_text}>"

```