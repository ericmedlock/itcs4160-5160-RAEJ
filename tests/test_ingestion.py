"""Phase 1: ingestion of the dictionary (CSV) and grammar (.vulgar) into Postgres.

Expected values come from docs/prototype/INGESTION_SPEC.txt sections 5-8.
"""

import collections
import hashlib
import json
import unicodedata
from pathlib import Path

import pytest

from app.ingestion.parse_dictionary import (
    choose_recipe,
    normalize_gloss,
    parse_derivations,
    parse_dictionary_source,
    parse_recipe,
    recipe_fits,
    source_row_hash,
    split_senses,
)
from app.ingestion.parse_grammar import (
    apply_orthography,
    compute_collisions,
    flatten_ops,
    parse_allomorphs,
    parse_grammar_editor,
    parse_grammar_source,
)
from app.models.schemas import GrammarRuleRecord, LexemeRecord, SenseRecord

DATA = Path(__file__).resolve().parents[1] / "data" / "conlang"
CSV = DATA / "YopowiDictionary.csv"
VULGAR = DATA / "Yopowi.vulgar"
LANG_CODE, LANG_NAME = "yopowi", "Yopowi"


# ----------------------------------------------------------------- unit: 5.3 / 5.4


@pytest.mark.unit
@pytest.mark.parametrize(
    "english, expected",
    [
        ("station (railroad; bus)", ["station (railroad; bus)"]),
        ("keep (save; retain); save", ["keep (save; retain)", "save"]),
        ("affect; influence; persuade", ["affect", "influence", "persuade"]),
        ("  eat ;; drink ; ", ["eat", "drink"]),
        ("have", ["have"]),
    ],
)
def test_split_senses(english, expected):
    assert split_senses(english) == expected


@pytest.mark.unit
@pytest.mark.parametrize(
    "gloss, expected",
    [
        ("button (pushbutton)", ("button", "pushbutton")),
        ("Have", ("have", None)),
        ("station (railroad; bus)", ("station", "railroad; bus")),
        ("feel (perceive) (sense)", ("feel", "perceive; sense")),
        ("  Big   Cat  ", ("big cat", None)),
        ("(a) thing", ("thing", "a")),
    ],
)
def test_normalize_gloss(gloss, expected):
    assert normalize_gloss(gloss) == expected


@pytest.mark.unit
def test_source_row_hash_uses_raw_values():
    expected = hashlib.sha1("yopowi|ab|/ab/|v.|affect; influence; persuade".encode()).hexdigest()
    assert source_row_hash("yopowi", "ab", "/ab/", "v.", "affect; influence; persuade") == expected


@pytest.mark.unit
def test_parse_dictionary_is_positional_and_keeps_homographs(tmp_path):
    csv_path = tmp_path / "dict.csv"
    # Header names the language differently on purpose: parsing must not depend on it.
    csv_path.write_text(
        "Elvish,Pronunciation,Part of speech,English\n"
        "i,/i/,pron.,them\n"
        "i,/i/,pron.,which\n"
        "abbig,/ˈabbig/,n.,button (pushbutton); knob\n",
        encoding="utf-8-sig",
    )
    lexemes = parse_dictionary_source(csv_path, "elvish")
    assert [x.spelling for x in lexemes] == ["i", "i", "abbig"]
    assert lexemes[0].source_row_hash != lexemes[1].source_row_hash
    assert lexemes[2].ipa == "ˈabbig"
    assert lexemes[2].pos_code == "n"
    assert lexemes[2].sense_count == 2
    assert lexemes[2].senses[0] == SenseRecord(sense_order=1, gloss="button (pushbutton)", gloss_norm="button", qualifier="pushbutton")


@pytest.mark.unit
def test_parse_dictionary_nfc_normalizes(tmp_path):
    decomposed = unicodedata.normalize("NFD", "café")
    csv_path = tmp_path / "dict.csv"
    csv_path.write_text(f"X,Pronunciation,Part of speech,English\n{decomposed},/{decomposed}/,n.,coffee\n", encoding="utf-8-sig")
    [lex] = parse_dictionary_source(csv_path, "x")
    assert lex.spelling == unicodedata.normalize("NFC", "café")
    assert lex.ipa == unicodedata.normalize("NFC", "café")


# ----------------------------------------------------------------- unit: 7.3


@pytest.mark.unit
def test_parse_allomorphs_conditional_prefix():
    assert parse_allomorphs("IF #V THEN ⁿd- ELSE ⁿdi-") == [
        {"if": "#V", "ipa": "ⁿd", "position": "prefix"},
        {"else": True, "ipa": "ⁿdi", "position": "prefix"},
    ]


@pytest.mark.unit
def test_parse_allomorphs_conditional_suffix():
    assert parse_allomorphs("IF V# THEN -lʧ ELSE -ulʧ") == [
        {"if": "V#", "ipa": "lʧ", "position": "suffix"},
        {"else": True, "ipa": "ulʧ", "position": "suffix"},
    ]


@pytest.mark.unit
@pytest.mark.parametrize("cell, ipa, position", [("ʧa-", "ʧa", "prefix"), ("-sk", "sk", "suffix"), (" hu- ", "hu", "prefix")])
def test_parse_allomorphs_simple(cell, ipa, position):
    assert parse_allomorphs(cell) == [{"ipa": ipa, "position": position}]


@pytest.mark.unit
def test_parse_allomorphs_nfc():
    decomposed = unicodedata.normalize("NFD", "é-")
    assert parse_allomorphs(decomposed)[0]["ipa"] == unicodedata.normalize("NFC", "é")


@pytest.mark.unit
def test_apply_orthography_is_ordered():
    rules = [["j", "y"], ["ⁿd", "nd"], ["ᵑg", "ng"], ["ᵐb", "mb"], ["ʧ", "ch"], ["ʦ", "ts"], ["x", "kh"]]
    assert apply_orthography("ⁿdi", rules) == "ndi"
    assert apply_orthography("ʧa", rules) == "cha"
    assert apply_orthography("ᵐbils", rules) == "mbils"
    assert apply_orthography("ˈxipxe", rules) == "khipkhe"
    assert apply_orthography("ju", rules) == "yu"


# ----------------------------------------------------------------- unit: 6.3 / 6.5


@pytest.mark.unit
@pytest.mark.parametrize(
    "recipe, expected",
    [
        ("law-DOER", [("base", "law", "law", None), ("affix", "DOER", "DOER", None)]),
        ("cook:v-DOER", [("base", "cook:v", "cook", "v"), ("affix", "DOER", "DOER", None)]),
        ("study:v-ACT.OF", [("base", "study:v", "study", "v"), ("affix", "ACT.OF", "ACT.OF", None)]),
        ("night middle", [("base", "night", "night", None), ("base", "middle", "middle", None)]),
        ("this:dem", [("base", "this:dem", "this", "dem")]),
        ("need_(require):v", [("base", "need_(require):v", "need (require)", "v")]),
        ("feel_(perceive,_sense)-ACT.OF", [("base", "feel_(perceive,_sense)", "feel (perceive, sense)", None), ("affix", "ACT.OF", "ACT.OF", None)]),
        # Not in the spec grammar, but real data: a hyphen followed by a non-affix token joins a second base.
        ("between-break:v", [("base", "between", "between", None), ("base", "break:v", "break", "v")]),
        ("big-AUG-ADVERB", [("base", "big", "big", None), ("affix", "AUG", "AUG", None), ("affix", "ADVERB", "ADVERB", None)]),
    ],
)
def test_parse_recipe(recipe, expected):
    assert [(p.part_kind, p.ref_text, p.word, p.pos) for p in parse_recipe(recipe)] == expected


ADVERB = [{"if": "V#", "ipa": "sk", "position": "suffix"}, {"else": True, "ipa": "isk", "position": "suffix"}]
PRODUCT_OF = [{"if": "V#", "ipa": "k", "position": "suffix"}, {"else": True, "ipa": "ik", "position": "suffix"}]
ACT_OF = [{"if": "#V", "ipa": "j", "position": "prefix"}, {"else": True, "ipa": "ju", "position": "prefix"}]


@pytest.mark.unit
def test_recipe_fits_checks_affix_edge_and_base_substring():
    assert recipe_fits("ˈʦexkustisk", affixes=[ADVERB], base_ipas=["ˈʦexkust"])
    assert not recipe_fits("ˈʦexkustisk", affixes=[ADVERB], base_ipas=["ˈrisent"])
    assert not recipe_fits("itik", affixes=[ACT_OF], base_ipas=["it"])
    assert recipe_fits("itik", affixes=[PRODUCT_OF], base_ipas=["it"])


@pytest.mark.unit
def test_choose_recipe_keeps_the_only_fitting_one():
    warnings = []
    assert choose_recipe("recently", ["recent-ADVERB", "late-ADVERB"], [False, True], warnings) == "late-ADVERB"
    assert warnings == []


@pytest.mark.unit
@pytest.mark.parametrize("fits", [[False, False], [True, True]])
def test_choose_recipe_falls_back_to_first_with_warning(fits):
    warnings = []
    assert choose_recipe("x", ["a-DOER", "b-DOER"], fits, warnings) == "a-DOER"
    assert len(warnings) == 1 and "x" in warnings[0]


def _lexeme(spelling, ipa, pos, english):
    senses = [SenseRecord(sense_order=i, gloss=g, gloss_norm=normalize_gloss(g)[0], qualifier=normalize_gloss(g)[1]) for i, g in enumerate(split_senses(english), 1)]
    return LexemeRecord(spelling=spelling, ipa=ipa, pos_code=pos, raw_english=english, source_row_hash=spelling + english, senses=senses)


@pytest.mark.unit
def test_ambiguous_base_prefers_candidate_inside_the_word(tmp_path):
    lexemes = [
        _lexeme("gegch", "gegʧ", "v", "study; understand"),
        _lexeme("kilt", "kilt", "v", "study"),
        _lexeme("kiltulch", "kiltulʧ", "n", "student"),
    ]
    vulgar = tmp_path / "x.vulgar"
    vulgar.write_text(json.dumps({
        "derivationalAffixes": {"value": "DOER = IF V# THEN -lʧ ELSE -ulʧ"},
        "derivedWords": {"value": "student : n = study:v-DOER"},
    }), encoding="utf-8")
    warnings = []
    [derivation] = parse_derivations(vulgar, lexemes, warnings=warnings)
    assert derivation.parts[0].base_row_hash == lexemes[1].source_row_hash
    assert "using kilt (form match)" in warnings[0]


# ----------------------------------------------------------------- unit: 7.1 / 7.2


def _ops(*lines):
    """Build Quill ops: each item is (text, attributes)."""
    ops = []
    for text, attrs in lines:
        if text is None:
            ops.append({"insert": {"divider": True}})
            continue
        ops.append({"insert": text})
        ops.append({"insert": "\n", "attributes": attrs} if attrs else {"insert": "\n"})
    return ops


@pytest.mark.unit
def test_flatten_ops_line_attributes_and_embeds():
    lines = flatten_ops(_ops(("Verbs", {"header": 2}), ("Prose here", None), (None, None), ("cell", {"table": "row-0000"})))
    assert [(l.text, l.attrs, l.is_embed) for l in lines] == [
        ("Verbs", {"header": 2}, False),
        ("Prose here", {}, False),
        ("", {}, True),
        ("cell", {"table": "row-0000"}, False),
    ]


@pytest.mark.unit
def test_flatten_ops_multiline_insert():
    ops = [{"insert": "a\nb\n"}, {"insert": "c"}, {"insert": "\n", "attributes": {"header": 2}}]
    assert [(l.text, l.attrs) for l in flatten_ops(ops)] == [("a", {}), ("b", {}), ("c", {"header": 2})]


VERB_OPS = _ops(
    ("Verbs", {"header": 2}),
    ("Verb affix table. Example: learn", {"code-block": True}),
    ("", {"table": "row-0000"}), ("Present", {"table": "row-0000"}), ("Past", {"table": "row-0000"}),
    ("1st Singular", {"table": "row-0001"}), ("ʧa-", {"table": "row-0001"}), ("IF #V THEN ⁿd- ELSE ⁿdi-", {"table": "row-0001"}),
    ("", None),
    ("{{Langname}} uses a standalone particle word for future tense:", None),
    ("Verb affix table. Example: learn", {"code-block": True}),
    # Same row id as the matrix header above: must still be a NEW table.
    ("Future", {"table": "row-0000"}), ("ᵐba -", {"table": "row-0000"}),
    ("", None),
    ("Verb affix table. Example: learn", {"code-block": True}),
    ("Singular", {"table": "row-0000"}), ("-", {"table": "row-0000"}),
    ("Perfect", {"table": "row-0001"}), ("ju-", {"table": "row-0001"}),
)


@pytest.mark.unit
def test_parse_grammar_editor_matrix_list_and_particle():
    rules, notes = parse_grammar_editor(VERB_OPS, lang_name="Testish", warnings=[])
    by_key = {r.rule_key: r for r in rules}
    assert set(by_key) == {"VERB.PRESENT.1SG", "VERB.PAST.1SG", "VERB.FUTURE", "VERB.PERFECT"}
    past = by_key["VERB.PAST.1SG"]
    assert past.kind == "affix"
    assert past.concept_tags == ["verb", "past", "1sg", "agreement"]
    assert past.doc == {
        "pos": "verb",
        "features": {"tense": "past", "person_number": "1SG"},
        "allomorphs": [{"if": "#V", "ipa": "ⁿd", "position": "prefix"}, {"else": True, "ipa": "ⁿdi", "position": "prefix"}],
        "source_section": "Verbs",
    }
    future = by_key["VERB.FUTURE"]
    assert future.kind == "particle"
    assert future.concept_tags == ["verb", "future"]
    assert future.doc["allomorphs"] == [{"ipa": "ᵐba", "position": "before_verb"}]
    assert by_key["VERB.PERFECT"].doc["features"] == {"category": "perfect"}
    assert notes["Verbs"] == ["Testish uses a standalone particle word for future tense:"]


@pytest.mark.unit
def test_parse_grammar_editor_pronoun_and_determiner_tables():
    ops = _ops(
        ("Pronouns", {"header": 2}),
        ("Pronoun table", {"code-block": True}),
        ("", {"table": "row-0000"}), ("Nominative", {"table": "row-0000"}), ("ACCusative", {"table": "row-0000"}),
        ("1st Singular", {"table": "row-0001"}), ("kid", {"table": "row-0001"}), ("ⁿdik", {"table": "row-0001"}),
        ("", None),
        ("Possession", {"header": 2}),
        ("Determiner table", {"code-block": True}),
        ("", {"table": "row-0000"}), ("Possessive", {"table": "row-0000"}),
        ("1st Singular", {"table": "row-0001"}), ("kigʧ", {"table": "row-0001"}),
    )
    rules, _ = parse_grammar_editor(ops, lang_name="X", warnings=[])
    by_key = {r.rule_key: r for r in rules}
    assert by_key["PRON.SET"].kind == "pronoun_set"
    assert by_key["PRON.SET"].doc == {"1SG": {"nom": "kid", "acc": "ⁿdik"}}
    assert by_key["POSS.DET.SET"].kind == "possessive_set"
    assert by_key["POSS.DET.SET"].doc == {"1SG": "kigʧ"}


@pytest.mark.unit
def test_compute_collisions():
    rules = [
        GrammarRuleRecord(rule_key="VERB.FUTURE", kind="particle", concept_tags=[], doc={"allomorphs": [{"ipa": "ᵐba", "position": "before_verb"}]}),
        GrammarRuleRecord(rule_key="VERB.PRESENT.1SG", kind="affix", concept_tags=[], doc={"allomorphs": [{"ipa": "ʧa", "position": "prefix"}]}),
        GrammarRuleRecord(rule_key="DER.LONG", kind="affix", concept_tags=[], doc={"allomorphs": [{"ipa": "abcd", "position": "suffix"}]}),
    ]
    lexemes = [
        LexemeRecord(spelling="mba", ipa="ᵐba", pos_code="v", raw_english="should", source_row_hash="h1", senses=[SenseRecord(sense_order=1, gloss="should", gloss_norm="should", qualifier=None)]),
        LexemeRecord(spelling="abcd", ipa="abcd", pos_code="n", raw_english="long", source_row_hash="h2", senses=[SenseRecord(sense_order=1, gloss="long", gloss_norm="long", qualifier=None)]),
    ]
    [collision] = compute_collisions(rules, lexemes)
    assert collision.rule_key == "COLLISION.ᵐba"
    assert collision.kind == "collision"
    assert collision.concept_tags == ["collision"]
    assert collision.doc == {"ipa": "ᵐba", "affix_rules": ["VERB.FUTURE"], "lexemes": ["mba 'should'"]}


@pytest.mark.unit
def test_grammar_rule_source_hash():
    rule = GrammarRuleRecord(rule_key="K", kind="affix", concept_tags=[], doc={"b": 1, "a": "ⁿd"})
    assert rule.source_hash == hashlib.sha1(json.dumps({"a": "ⁿd", "b": 1}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


# ----------------------------------------------------------------- unit: real files, parsed without a database


@pytest.fixture(scope="module")
def real_lexemes():
    return parse_dictionary_source(CSV, LANG_CODE)


@pytest.mark.unit
def test_real_dictionary_counts(real_lexemes):
    assert len(real_lexemes) == 3015
    assert sum(x.sense_count for x in real_lexemes) == 4402
    hubs = sorted(((x.spelling, x.sense_count) for x in real_lexemes if x.sense_count >= 10), key=lambda t: -t[1])
    assert hubs == [("kult", 29), ("gegch", 14), ("go", 13), ("cho", 10), ("ik", 10)]
    assert len({s.gloss_norm for x in real_lexemes for s in x.senses}) == 3676
    assert not [s for x in real_lexemes for s in x.senses if "(" in s.gloss and ")" not in s.gloss]
    assert len({x.source_row_hash for x in real_lexemes}) == 3015


@pytest.mark.unit
def test_real_grammar_rules():
    warnings = []
    rules = parse_grammar_source(VULGAR, LANG_CODE, LANG_NAME, warnings=warnings)
    kinds = collections.Counter(r.kind for r in rules)
    assert kinds == {"affix": 34, "particle": 2, "pronoun_set": 1, "possessive_set": 1, "orthography": 1, "typology": 1}
    by_key = {r.rule_key: r for r in rules}
    assert len([k for k in by_key if k.startswith("DER.")]) == 14
    assert by_key["VERB.PAST.1SG"].doc["allomorphs"] == [
        {"if": "#V", "ipa": "ⁿd", "position": "prefix"},
        {"else": True, "ipa": "ⁿdi", "position": "prefix"},
    ]
    assert {"NOUN.PLURAL", "NOUN.POSSESSIVE", "ADJ.COMPARATIVE", "ADJ.SUPERLATIVE", "VERB.PERFECT", "VERB.PASSIVE", "VERB.IMPERATIVE", "VERB.QUESTION"} <= set(by_key)
    assert by_key["VERB.PROGRESSIVE"].kind == "particle"
    typology = by_key["TYPOLOGY"].doc
    assert (typology["word_order"], typology["adjective"], typology["adposition"], typology["articles"], typology["number_base"]) == (
        "S-V-IO-O", "after_noun", "postposition", "none", 10,
    )
    assert not any("{{Langname}}" in line for lines in typology["notes"].values() for line in lines)
    assert by_key["ORTHOGRAPHY"].doc["ipa_to_spelling"][0] == ["j", "y"]
    assert warnings == []


@pytest.mark.unit
def test_real_collisions(real_lexemes):
    collisions = compute_collisions(parse_grammar_source(VULGAR, LANG_CODE, LANG_NAME), real_lexemes)
    assert len(collisions) == 28
    by_key = {c.rule_key: c for c in collisions}
    assert "mba 'should'" in by_key["COLLISION.ᵐba"].doc["lexemes"]
    assert by_key["COLLISION.ʧa"].doc["affix_rules"] == ["VERB.PRESENT.1SG"]


@pytest.mark.unit
def test_real_derivations(real_lexemes):
    warnings = []
    derivations = parse_derivations(VULGAR, real_lexemes, warnings=warnings)
    assert len(derivations) == 347
    parts = [p for d in derivations for p in d.parts]
    assert len(parts) == 654
    assert collections.Counter(p.part_kind for p in parts) == {"base": 406, "affix": 248}
    assert all(p.base_row_hash for p in parts if p.part_kind == "base")
    recipes = {d.english_head: d.recipe for d in derivations}
    assert recipes["recently"] == "late-ADVERB"
    assert recipes["spelling"] == "spell-PRODUCT.OF"
    assert recipes["logical"] == "logic-RELATING.TO"
    assert len([w for w in warnings if w.startswith("ambiguous head")]) == 4
    assert not [w for w in warnings if w.startswith(("unresolved", "unmatched", "conflict unresolved"))]


# ----------------------------------------------------------------- db: load into the real Postgres


def _counts(conn, lang_code):
    q = {
        "lexeme": "SELECT count(*) FROM lexeme x JOIN lang l USING (lang_id) WHERE l.code=%s",
        "sense": "SELECT count(*) FROM sense s JOIN lexeme x USING (lexeme_id) JOIN lang l USING (lang_id) WHERE l.code=%s",
        "hubs": "SELECT count(*) FROM lexeme x JOIN lang l USING (lang_id) WHERE l.code=%s AND is_polysemous_hub",
        "derived_lexemes": "SELECT count(*) FROM lexeme x JOIN lang l USING (lang_id) WHERE l.code=%s AND is_derived",
        "derivation": "SELECT count(*) FROM derivation d JOIN lexeme x ON x.lexeme_id=d.derived_lexeme_id JOIN lang l USING (lang_id) WHERE l.code=%s",
        "derivation_part": "SELECT count(*) FROM derivation_part p JOIN derivation d USING (derivation_id) JOIN lexeme x ON x.lexeme_id=d.derived_lexeme_id JOIN lang l USING (lang_id) WHERE l.code=%s",
        "base_parts": "SELECT count(*) FROM derivation_part p JOIN derivation d USING (derivation_id) JOIN lexeme x ON x.lexeme_id=d.derived_lexeme_id JOIN lang l USING (lang_id) WHERE l.code=%s AND part_kind='base'",
        "unresolved_bases": "SELECT count(*) FROM derivation_part p JOIN derivation d USING (derivation_id) JOIN lexeme x ON x.lexeme_id=d.derived_lexeme_id JOIN lang l USING (lang_id) WHERE l.code=%s AND part_kind='base' AND base_lexeme_id IS NULL",
        "grammar_rule": "SELECT count(*) FROM grammar_rule g JOIN lang l USING (lang_id) WHERE l.code=%s",
        "distinct_gloss_norm": "SELECT count(DISTINCT gloss_norm) FROM sense s JOIN lexeme x USING (lexeme_id) JOIN lang l USING (lang_id) WHERE l.code=%s",
        "broken_parens": "SELECT count(*) FROM sense s JOIN lexeme x USING (lexeme_id) JOIN lang l USING (lang_id) WHERE l.code=%s AND gloss LIKE '%%(%%' AND gloss NOT LIKE '%%)%%'",
    }
    out = {}
    with conn.cursor() as cur:
        for name, sql in q.items():
            cur.execute(sql, (lang_code,))
            out[name] = cur.fetchone()[0]
    return out


EXPECTED_COUNTS = {
    "lexeme": 3015, "sense": 4402, "hubs": 5, "derived_lexemes": 347, "derivation": 347,
    "derivation_part": 654, "base_parts": 406, "unresolved_bases": 0, "grammar_rule": 68,
    "distinct_gloss_norm": 3676, "broken_parens": 0,
}


@pytest.fixture(scope="module")
def ingested(pg_params):
    from app.ingestion.run_ingestion import run

    return run(LANG_CODE, LANG_NAME, CSV, VULGAR, conn_params=pg_params)


@pytest.mark.db
def test_ingest_counts(ingested, pg_conn):
    assert _counts(pg_conn, LANG_CODE) == EXPECTED_COUNTS
    assert ingested.counts["lexeme"] == 3015
    assert ingested.counts["grammar_rule"] == 68


MAX_IDS = "SELECT (SELECT max(lexeme_id) FROM lexeme), (SELECT max(sense_id) FROM sense), (SELECT max(rule_id) FROM grammar_rule)"


@pytest.mark.db
def test_ingest_twice_is_idempotent(ingested, pg_params, pg_conn):
    from app.ingestion.run_ingestion import run

    with pg_conn.cursor() as cur:
        cur.execute(MAX_IDS)
        ids_before = cur.fetchone()
    second = run(LANG_CODE, LANG_NAME, CSV, VULGAR, conn_params=pg_params)
    assert second.counts == ingested.counts
    assert second.stale_removed == {"lexeme": 0, "derivation": 0, "grammar_rule": 0}
    assert _counts(pg_conn, LANG_CODE) == EXPECTED_COUNTS
    with pg_conn.cursor() as cur:
        cur.execute(MAX_IDS)
        assert cur.fetchone() == ids_before


@pytest.mark.db
def test_spot_kult_and_station(ingested, pg_conn):
    with pg_conn.cursor() as cur:
        cur.execute("SELECT sense_count FROM lexeme WHERE spelling='kult'")
        assert cur.fetchone()[0] == 29
        cur.execute("SELECT x.spelling FROM sense s JOIN lexeme x USING (lexeme_id) WHERE s.gloss='station (railroad; bus)'")
        assert [r[0] for r in cur.fetchall()] == ["chikh"]


@pytest.mark.db
def test_spot_eat_candidates(ingested, pg_conn):
    with pg_conn.cursor() as cur:
        cur.execute("SELECT spelling, sense_count FROM v_gloss_candidates WHERE lang_code=%s AND gloss_norm='eat' ORDER BY sense_count", (LANG_CODE,))
        assert cur.fetchall() == [("khipkhe", 1), ("kult", 29)]


@pytest.mark.db
def test_spot_grammar_and_derivations(ingested, pg_conn):
    with pg_conn.cursor() as cur:
        cur.execute("SELECT doc->'allomorphs' FROM grammar_rule WHERE rule_key='VERB.PAST.1SG'")
        assert cur.fetchone()[0] == [{"if": "#V", "ipa": "ⁿd", "position": "prefix"}, {"else": True, "ipa": "ⁿdi", "position": "prefix"}]
        cur.execute(
            """SELECT x.spelling, p.part_kind, p.ref_text, b.spelling
               FROM derivation d JOIN lexeme x ON x.lexeme_id=d.derived_lexeme_id
               JOIN derivation_part p USING (derivation_id) LEFT JOIN lexeme b ON b.lexeme_id=p.base_lexeme_id
               WHERE d.english_head='lawyer' ORDER BY p.part_order"""
        )
        assert cur.fetchall() == [("likulch", "base", "law", "lik"), ("likulch", "affix", "DOER", None)]
        cur.execute("SELECT recipe FROM derivation WHERE english_head='recently'")
        assert cur.fetchone()[0] == "late-ADVERB"
        cur.execute("SELECT doc->'lexemes' FROM grammar_rule WHERE rule_key='COLLISION.ᵐba'")
        assert "mba 'should'" in cur.fetchone()[0]


@pytest.mark.db
def test_pos_seeded_and_unknown_pos_fails(pg_conn):
    from app.ingestion.load import load_lexicon, upsert_lang

    with pg_conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM pos")
        assert cur.fetchone()[0] == 12
        lang_id = upsert_lang(cur, "badpos", "Bad POS", {})
        bad = LexemeRecord(spelling="zz", ipa="zz", pos_code="xyz", raw_english="z", source_row_hash="hz", senses=[SenseRecord(sense_order=1, gloss="z", gloss_norm="z", qualifier=None)])
        with pytest.raises(ValueError, match="xyz"):
            load_lexicon(cur, lang_id, [bad])


@pytest.mark.db
def test_demo_queries_run(ingested, pg_conn):
    sql = (Path(__file__).resolve().parents[1] / "db" / "queries.sql").read_text()
    statements = [s.strip() for s in sql.split(";") if any(l.strip() and not l.strip().startswith("--") for l in s.splitlines())]
    assert len(statements) == 4
    with pg_conn.cursor() as cur:
        for statement in statements:
            cur.execute(statement)
            assert cur.fetchall(), statement
