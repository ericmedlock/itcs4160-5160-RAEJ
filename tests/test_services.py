"""Phase 3: dictionary, grammar and vector services."""

import datetime as dt
from pathlib import Path

import pytest

from app.services import dictionary_service, grammar_service
from app.services.vector_service import query_text

DATA = Path(__file__).resolve().parents[1] / "data" / "conlang"


@pytest.mark.unit
def test_dictionary_service_reads_registry(registry):
    assert [lx.spelling for lx, _ in dictionary_service.lookup_gloss(registry, "eat")] == ["khipkhe", "kult"]
    assert dictionary_service.lookup_gloss(registry, "devour") == []
    assert [lx.spelling for lx in dictionary_service.lookup_spelling(registry, "Kult")] == ["kult"]


@pytest.mark.unit
def test_grammar_service_two_query_types(registry):
    rules = grammar_service.get_grammar_rules(registry, [["verb", "past", "1sg", "agreement"]])
    assert [r.rule_key for r in rules] == ["VERB.PAST.1SG"]
    morphology = grammar_service.get_morphology_info(registry, "ndikult")
    assert any(a.spelling == "kult" and a.affixes == ["VERB.PAST.1SG"] for a in morphology.analyses)


@pytest.mark.unit
@pytest.mark.parametrize("lemma, pos, expected", [("devour", "VERB", "verb: devour"), ("purchase", "NOUN", "noun: purchase"), ("swiftly", "ADV", "adverb: swiftly"), ("x", "X", "x")])
def test_vector_query_text_matches_document_format(lemma, pos, expected):
    assert query_text(lemma, pos) == expected


# ----------------------------------------------------------------- live + db: real embeddings in a test database


@pytest.fixture(scope="module")
def embedded_db(pg_params, tmp_path_factory):
    from app.llm.embeddings import get_embedder
    from app.pipeline.__main__ import run_pipeline

    embedder = get_embedder()
    run_pipeline("yopowi", "Yopowi", DATA / "YopowiDictionary.csv", DATA / "Yopowi.vulgar",
                 data_dir=tmp_path_factory.mktemp("lake"), conn_params=pg_params, embedder=embedder, today=dt.date(2026, 10, 10))
    return pg_params, embedder


@pytest.mark.live
@pytest.mark.db
def test_vector_fallback_for_oov_probes(embedded_db):
    import psycopg2

    from app.services.vector_service import DEFAULT_THRESHOLD, PgVectorSearcher

    params, embedder = embedded_db
    with psycopg2.connect(**params) as conn, conn.cursor() as cur:
        cur.execute("SELECT lang_id FROM lang WHERE code='yopowi'")
        lang_id = cur.fetchone()[0]
    searcher = PgVectorSearcher(lambda: psycopg2.connect(**params), embedder, lang_id)
    hits = searcher.search(query_text("devour", "VERB"), top=5)
    print("devour ->", [(h.spelling, h.gloss, round(h.similarity, 3)) for h in hits])
    # Plan requirement: the OOV probe gets a result above the documented threshold. (Its meaning is wrong:
    # nomic-embed ranks 'devastate' first. Recorded as a known limitation; R@5 measures meaning.)
    assert hits and hits[0].similarity >= DEFAULT_THRESHOLD
    assert len({h.lexeme_id for h in hits}) == len(hits)
    hound = searcher.search(query_text("hound", "NOUN"), top=5)
    print("hound ->", [(h.spelling, h.gloss, round(h.similarity, 3)) for h in hound])
    assert hound[0].spelling == "nohisu" and hound[0].similarity >= DEFAULT_THRESHOLD
