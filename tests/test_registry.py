"""In-memory LanguageRegistry (lexicon only) and the per-request Grammar value.

Gate 1: grammar is no longer held in memory between requests; it is read from Postgres per request
(tests/test_grammar_service.py). The startup check still counts grammar rules, with a SQL COUNT.
"""

from pathlib import Path

import pytest

from app.registry import LanguageRegistry, RegistryError

DATA = Path(__file__).resolve().parents[1] / "data" / "conlang"


@pytest.mark.unit
def test_counts(registry):
    assert registry.counts == {"lexeme": 3015, "sense": 4402, "grammar_rule": 68}


@pytest.mark.unit
def test_registry_holds_no_grammar(registry):
    assert not hasattr(registry, "grammar")


@pytest.mark.unit
def test_by_gloss_most_specific_first(registry):
    assert [(lx.spelling, lx.sense_count) for lx, _ in registry.lexicon.by_gloss["eat"]] == [("khipkhe", 1), ("kult", 29)]
    assert [lx.spelling for lx, _ in registry.lexicon.by_gloss["understand"]] == ["kol", "gegch", "kult"]


@pytest.mark.unit
def test_by_spelling_ipa_and_multiword(registry):
    assert [lx.ipa for lx in registry.lexicon.by_spelling["kult"]] == ["kult"]
    assert [lx.spelling for lx in registry.lexicon.by_ipa["xipxe"]] == ["khipkhe"]
    assert "ye nal" in registry.lexicon.multiword
    assert registry.lexicon.max_words >= 2
    assert "kult" in registry.lexicon.stems


@pytest.mark.unit
def test_rules_for_tag_groups_is_exact(grammar):
    keys = [r.rule_key for r in grammar.rules_for([["verb", "past", "1sg", "agreement"], ["typology", "word_order"]])]
    assert keys == ["TYPOLOGY", "VERB.PAST.1SG"]
    assert [r.rule_key for r in grammar.rules_for([["noun", "plural"]])] == ["NOUN.PLURAL"]
    assert [r.rule_key for r in grammar.rules_for([["pronoun"]])] == ["PRON.SET"]


@pytest.mark.unit
def test_by_tag_and_by_form(grammar):
    assert "VERB.PAST.1SG" in grammar.by_tag["past"]
    spelled = {(f.rule_key, f.condition) for f in grammar.by_form["ndi"]}
    assert ("VERB.PAST.1SG", None) in spelled
    assert {f.rule_key for f in grammar.by_form["ⁿdi"]} >= {"VERB.PAST.1SG"}
    assert any(f.kind == "particle" and f.rule_key == "VERB.FUTURE" for f in grammar.by_form["mba"])


@pytest.mark.unit
def test_collisions_by_spelled_form(grammar):
    assert grammar.collisions["mba"].rule_key == "COLLISION.ᵐba"
    assert grammar.collisions["cha"].rule_key == "COLLISION.ʧa"


@pytest.mark.unit
def test_render_prompt_has_both_forms(grammar):
    text = grammar.render_prompt([["verb", "past", "1sg", "agreement"], ["orthography", "spelling"]])
    assert "ndi- /ⁿdi-/" in text
    assert "ORTHOGRAPHY" in text


@pytest.mark.unit
def test_spell(grammar):
    assert grammar.spell("ˈxipxe") == "khipkhe"


@pytest.mark.unit
def test_refuses_empty_or_mismatched_counts(registry):
    with pytest.raises(RegistryError, match="empty"):
        LanguageRegistry.from_records("x", "X", [], [])
    with pytest.raises(RegistryError, match="lexeme"):
        registry.check_counts({"lexeme": 3000, "sense": 4402, "grammar_rule": 68})
    registry.check_counts({"lexeme": 3015, "sense": 4402, "grammar_rule": 68, "derivation": 347})


# ----------------------------------------------------------------- db


@pytest.fixture(scope="module")
def ingested_db(pg_params):
    from app.ingestion.run_ingestion import run

    run("yopowi", "Yopowi", DATA / "YopowiDictionary.csv", DATA / "Yopowi.vulgar", conn_params=pg_params)
    return pg_params


@pytest.mark.db
def test_load_from_database_matches_records(ingested_db, pg_conn, registry):
    loaded = LanguageRegistry.load(pg_conn, "yopowi")
    assert loaded.counts == registry.counts
    assert [lx.spelling for lx, _ in loaded.lexicon.by_gloss["eat"]] == ["khipkhe", "kult"]
    assert loaded.lang_id >= 1
    assert loaded.name == "Yopowi"


@pytest.mark.db
def test_load_refuses_when_ingest_counts_disagree(ingested_db, pg_conn):
    with pg_conn.cursor() as cur:
        cur.execute("UPDATE lang SET source_meta = jsonb_set(source_meta, '{counts,lexeme}', '1') WHERE code='yopowi'")
    with pytest.raises(RegistryError, match="lexeme"):
        LanguageRegistry.load(pg_conn, "yopowi")
    pg_conn.rollback()


@pytest.mark.db
def test_load_refuses_unknown_language(ingested_db, pg_conn):
    with pytest.raises(RegistryError, match="klingon"):
        LanguageRegistry.load(pg_conn, "klingon")


@pytest.mark.db
def test_resolve_lang_code_without_config(ingested_db, pg_conn):
    """Gate 5: no hard-coded default language. Explicit code wins; otherwise the only language in the database."""
    from app.registry import resolve_lang_code

    assert resolve_lang_code(pg_conn, "anything") == "anything"
    assert resolve_lang_code(pg_conn, None) == "yopowi"
    with pg_conn.cursor() as cur:
        cur.execute("INSERT INTO lang (code, name) VALUES ('second', 'Second')")
    with pytest.raises(RegistryError, match=r"several languages are loaded \(second, yopowi\); set RAEJ_LANG_CODE"):
        resolve_lang_code(pg_conn, None)
    pg_conn.rollback()
    with pg_conn.cursor() as cur:  # an empty lang table, visible only inside this rolled-back transaction
        cur.execute("CREATE SCHEMA empty_ns; CREATE TABLE empty_ns.lang (code text); SET LOCAL search_path = empty_ns")
    with pytest.raises(RegistryError, match="no language"):
        resolve_lang_code(pg_conn, None)
    pg_conn.rollback()
