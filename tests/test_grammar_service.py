"""Gate 1: grammar rules are read from Postgres at request time (team decision on main, spec 7.10).

No in-memory grammar registry: every call queries grammar_rule, so a re-ingest is visible without a restart.
"""

import json
from pathlib import Path

import psycopg2
import pytest

from app.controller.english_parser import parse as parse_english
from app.controller.router import TranslationEngine
from app.grammar import SqlGrammarSource
from app.registry import LanguageRegistry
from app.services import grammar_service
from tests.fakes import FakeLLM, StaticGrammarSource

DATA = Path(__file__).resolve().parents[1] / "data" / "conlang"
SENTENCES = Path(__file__).resolve().parents[1] / "evaluation" / "test_sentences" / "reference_sentences.json"


@pytest.fixture(scope="module")
def ingested_db(pg_params):
    from app.ingestion.run_ingestion import run

    run("yopowi", "Yopowi", DATA / "YopowiDictionary.csv", DATA / "Yopowi.vulgar", conn_params=pg_params)
    return pg_params


@pytest.fixture
def conn(ingested_db):
    c = psycopg2.connect(**ingested_db)
    yield c
    c.rollback()
    c.close()


def keys(rules):
    return [r.rule_key for r in rules]


@pytest.mark.db
def test_get_grammar_rules_contains_all_tags(conn):
    assert keys(grammar_service.get_grammar_rules(["verb", "past", "1sg"], "yopowi", conn)) == ["VERB.PAST.1SG"]
    assert keys(grammar_service.get_grammar_rules(["noun", "plural"], "yopowi", conn)) == ["NOUN.PLURAL"]
    assert len(grammar_service.get_grammar_rules(["verb", "past"], "yopowi", conn)) == 6


@pytest.mark.db
def test_get_rules_by_kind(conn):
    assert keys(grammar_service.get_rules_by_kind("typology", "yopowi", conn)) == ["TYPOLOGY"]
    assert len(grammar_service.get_rules_by_kind("collision", "yopowi", conn)) == 28
    assert len(grammar_service.get_rules_by_kind("affix", "yopowi", conn)) == 34


@pytest.mark.db
def test_get_all_rules_ordered_by_kind_then_key(conn):
    rules = grammar_service.get_all_rules("yopowi", conn)
    assert len(rules) == 68
    kinds = [r.kind for r in rules]
    assert kinds == sorted(kinds)
    for kind in set(kinds):  # within a kind: rule_key order as Postgres collates it (not Python code-point order)
        assert [r.rule_key for r in rules if r.kind == kind] == keys(grammar_service.get_rules_by_kind(kind, "yopowi", conn))
    assert all(r.lang == "yopowi" for r in rules)


@pytest.mark.db
def test_get_morphology_info_includes_collision(conn):
    info = grammar_service.get_morphology_info("ᵐba", "yopowi", conn)
    assert "VERB.FUTURE" in keys(info["rules"])
    assert info["collision"].rule_key == "COLLISION.ᵐba"
    past = grammar_service.get_morphology_info("ⁿd", "yopowi", conn)
    assert keys(past["rules"]) == ["VERB.PAST.1SG"] and past["collision"] is None
    also_word = grammar_service.get_morphology_info("ⁿdi", "yopowi", conn)  # ndi = 'his' / 'thing'
    assert also_word["collision"].rule_key == "COLLISION.ⁿdi"


@pytest.mark.db
@pytest.mark.parametrize("call", [
    lambda c: grammar_service.get_grammar_rules(["verb"], "klingon", c),
    lambda c: grammar_service.get_rules_by_kind("affix", "klingon", c),
    lambda c: grammar_service.get_all_rules("klingon", c),
    lambda c: grammar_service.get_morphology_info("ᵐba", "klingon", c),
])
def test_unknown_language_raises(conn, call):
    with pytest.raises(ValueError, match="klingon"):
        call(conn)


@pytest.mark.db
def test_opens_its_own_connection_when_none_given(ingested_db, monkeypatch):
    for key, env in (("host", "POSTGRES_HOST"), ("port", "POSTGRES_PORT"), ("user", "POSTGRES_USER"),
                     ("password", "POSTGRES_PASSWORD"), ("dbname", "POSTGRES_DB")):
        monkeypatch.setenv(env, str(ingested_db[key]))
    assert len(grammar_service.get_all_rules("yopowi")) == 68


@pytest.mark.db
def test_sql_source_selects_the_same_rules_as_the_static_source(ingested_db, registry, grammar):
    """SQL @> (rule contains all tags of a group) == the in-memory selection, on all 40 reference sentences."""
    sql = SqlGrammarSource(lambda: psycopg2.connect(**ingested_db), "yopowi")
    static = StaticGrammarSource(grammar)
    sentences = json.loads(SENTENCES.read_text())["sentences"]
    for s in sentences:
        groups = parse_english(s["english"], known_glosses=registry.lexicon.by_gloss).tag_groups
        assert keys(sql.rules_for(groups)) == keys(static.rules_for(groups)), s["english"]
    assert len(sql.grammar().rules) == 68


@pytest.mark.db
def test_grammar_change_is_visible_without_restart(ingested_db):
    """The point of runtime SQL: edit a rule in the database and the next request's prompt uses it."""
    connect = lambda: psycopg2.connect(**ingested_db)  # noqa: E731
    c = connect()
    registry = LanguageRegistry.load(c, "yopowi")
    c.close()
    llm = FakeLLM([json.dumps({"translation": "x", "notes": ""})] * 2)
    engine = TranslationEngine(registry, llm, grammar=SqlGrammarSource(connect, "yopowi"))
    engine.translate("I eat apples.", "en", "yopowi")
    assert "MARKER-RULE-EDIT" not in llm.prompts[0][0].content
    c = connect()
    try:
        with c.cursor() as cur:
            cur.execute("""UPDATE grammar_rule SET doc = jsonb_set(doc, '{word_order}', '"MARKER-RULE-EDIT"')
                           WHERE rule_key = 'TYPOLOGY'""")
        c.commit()
        engine.translate("I eat apples.", "en", "yopowi")
        assert "MARKER-RULE-EDIT" in llm.prompts[1][0].content
    finally:
        with c.cursor() as cur:
            cur.execute("""UPDATE grammar_rule SET doc = jsonb_set(doc, '{word_order}', '"S-V-IO-O"') WHERE rule_key = 'TYPOLOGY'""")
        c.commit()
        c.close()
