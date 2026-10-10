-- RAEJ demo queries (Sprint 2 deliverable). Run after ingestion.

-- Q1 join + filter: English -> Yopowi candidates, most specific first
SELECT spelling, ipa, pos_code, sense_count, qualifier
FROM v_gloss_candidates
WHERE lang_code = 'yopowi' AND gloss_norm = 'eat'
ORDER BY sense_count, spelling;

-- Q2 aggregation: polysemy profile by part of speech
SELECT pos_code, count(*) AS lexemes, sum(sense_count) AS senses,
       round(avg(sense_count), 2) AS avg_senses, max(sense_count) AS max_senses,
       count(*) FILTER (WHERE is_polysemous_hub) AS hubs
FROM lexeme GROUP BY pos_code ORDER BY lexemes DESC;

-- Q3 JSONB: grammar rules for a concept
SELECT rule_key, doc->'allomorphs'
FROM grammar_rule
WHERE concept_tags @> ARRAY['verb','past','1sg'];

-- Q4 relationship traversal: what a word is built from
SELECT d.english_head, x.spelling AS word, p.part_order, p.part_kind,
       p.ref_text, b.spelling AS base_word
FROM derivation d
JOIN lexeme x          ON x.lexeme_id = d.derived_lexeme_id
JOIN derivation_part p ON p.derivation_id = d.derivation_id
LEFT JOIN lexeme b     ON b.lexeme_id = p.base_lexeme_id
WHERE d.english_head IN ('lawyer', 'midnight')
ORDER BY 1, 3;
