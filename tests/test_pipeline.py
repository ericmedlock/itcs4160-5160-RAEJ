"""Phase 2: Bronze -> Silver -> Gold processing and the embedding job."""

import datetime as dt
import json
import os
import shutil
from pathlib import Path

import psycopg2
import pytest

from app.grammar_text import render_rule
from app.pipeline.bronze import run_bronze
from app.pipeline.formatting import format_embed_text, polysemy_bucket
from tests.fakes import FakeEmbedder

DATA = Path(__file__).resolve().parents[1] / "data" / "conlang"
CSV = DATA / "YopowiDictionary.csv"
VULGAR = DATA / "Yopowi.vulgar"
ORTHO = [["j", "y"], ["ⁿd", "nd"], ["ᵑg", "ng"], ["ᵐb", "mb"], ["ʧ", "ch"], ["ʦ", "ts"], ["x", "kh"]]


# ----------------------------------------------------------------- unit


@pytest.mark.unit
@pytest.mark.parametrize(
    "pos_label, gloss, siblings, expected",
    [
        ("verb", "grasp", ["understand", "comprehend", "fathom", "get"], "verb: grasp (understand, comprehend, fathom)"),
        ("verb", "eat", [], "verb: eat"),
        ("noun", "button (pushbutton)", ["knob"], "noun: button (pushbutton) (knob)"),
    ],
)
def test_format_embed_text(pos_label, gloss, siblings, expected):
    assert format_embed_text(pos_label, gloss, siblings) == expected


@pytest.mark.unit
@pytest.mark.parametrize("count, bucket", [(1, "1"), (2, "2-3"), (3, "2-3"), (4, "4-9"), (9, "4-9"), (10, "10+"), (29, "10+")])
def test_polysemy_bucket(count, bucket):
    assert polysemy_bucket(count) == bucket


@pytest.mark.unit
def test_bronze_copies_then_skips_unchanged(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "d.csv").write_text("h1,h2\na,b\nc,d\n", encoding="utf-8")
    (src / "g.vulgar").write_text("{}", encoding="utf-8")
    lake = tmp_path / "lake"

    first = run_bronze("xx", [src / "d.csv", src / "g.vulgar"], lake, today=dt.date(2026, 10, 10))
    assert sorted(first.copied) == ["d.csv", "g.vulgar"] and first.skipped == []
    day_dir = lake / "bronze" / "xx" / "2026-10-10"
    manifest = json.loads((day_dir / "manifest.json").read_text())
    entries = {e["file"]: e for e in manifest["files"]}
    assert entries["d.csv"]["row_count"] == 2
    assert entries["d.csv"]["size"] == len("h1,h2\na,b\nc,d\n")
    assert len(entries["g.vulgar"]["sha256"]) == 64
    assert (day_dir / "d.csv").read_text() == "h1,h2\na,b\nc,d\n"

    second = run_bronze("xx", [src / "d.csv", src / "g.vulgar"], lake, today=dt.date(2026, 10, 11))
    assert second.copied == [] and sorted(second.skipped) == ["d.csv", "g.vulgar"]
    assert not (lake / "bronze" / "xx" / "2026-10-11").exists()
    assert second.paths["d.csv"] == day_dir / "d.csv"


@pytest.mark.unit
def test_bronze_copies_only_changed_file(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "d.csv").write_text("h\n1\n", encoding="utf-8")
    (src / "g.vulgar").write_text("{}", encoding="utf-8")
    lake = tmp_path / "lake"
    run_bronze("xx", [src / "d.csv", src / "g.vulgar"], lake, today=dt.date(2026, 10, 10))
    (src / "d.csv").write_text("h\n1\n2\n", encoding="utf-8")

    result = run_bronze("xx", [src / "d.csv", src / "g.vulgar"], lake, today=dt.date(2026, 10, 12))
    assert result.copied == ["d.csv"] and result.skipped == ["g.vulgar"]
    new_dir = lake / "bronze" / "xx" / "2026-10-12"
    assert result.paths["d.csv"] == new_dir / "d.csv"
    assert result.paths["g.vulgar"] == lake / "bronze" / "xx" / "2026-10-10" / "g.vulgar"
    manifest = json.loads((new_dir / "manifest.json").read_text())
    assert {e["file"]: e["row_count"] for e in manifest["files"]} == {"d.csv": 2, "g.vulgar": None}


@pytest.mark.unit
def test_render_affix_rule_gives_ipa_and_spelling():
    doc = {"pos": "verb", "features": {"tense": "past", "person_number": "1SG"},
           "allomorphs": [{"if": "#V", "ipa": "ⁿd", "position": "prefix"}, {"else": True, "ipa": "ⁿdi", "position": "prefix"}]}
    text = render_rule("VERB.PAST.1SG", "affix", doc, ORTHO)
    assert text.startswith("VERB.PAST.1SG")
    assert "nd- /ⁿd-/ if the stem starts with a vowel" in text
    assert "otherwise ndi- /ⁿdi-/" in text


@pytest.mark.unit
def test_render_particle_suffix_collision_and_orthography():
    assert "separate word mba /ᵐba/ before the verb" in render_rule(
        "VERB.FUTURE", "particle", {"pos": "verb", "allomorphs": [{"ipa": "ᵐba", "position": "before_verb"}]}, ORTHO)
    assert "-ulch /-ulʧ/" in render_rule(
        "DER.DOER", "affix", {"features": {"derivation": "DOER"}, "allomorphs": [{"ipa": "ulʧ", "position": "suffix"}]}, ORTHO)
    collision = render_rule("COLLISION.ᵐba", "collision", {"ipa": "ᵐba", "affix_rules": ["VERB.FUTURE"], "lexemes": ["mba 'should'"]}, ORTHO)
    assert "mba /ᵐba/" in collision and "VERB.FUTURE" in collision and "mba 'should'" in collision
    ortho = render_rule("ORTHOGRAPHY", "orthography", {"ipa_to_spelling": ORTHO, "conditions": {}}, ORTHO)
    assert "ʧ→ch" in ortho


@pytest.mark.unit
def test_render_pronoun_and_typology():
    pron = render_rule("PRON.SET", "pronoun_set", {"1SG": {"nom": "kid", "acc": "ⁿdik"}}, ORTHO)
    assert "1SG: subject kid, object ndik" in pron
    typ = render_rule("TYPOLOGY", "typology", {"word_order": "S-V-IO-O", "adjective": "after_noun", "adposition": "postposition",
                                               "articles": "none", "number_base": 10, "notes": {}}, ORTHO)
    assert "S-V-IO-O" in typ and "after the noun" in typ and "postpositions" in typ and "no articles" in typ


# ----------------------------------------------------------------- spark


@pytest.fixture(scope="module")
def spark():
    from app.pipeline.gold_spark import spark_session

    session = spark_session("local[2]")
    yield session
    session.stop()


@pytest.mark.spark
def test_spark_sense_doc_and_gloss_lookup(spark):
    from app.pipeline.gold_spark import build_gloss_lookup, build_sense_doc

    pos = spark.createDataFrame([("v", "verb", True)], ["pos_code", "label", "open_class"])
    lexeme = spark.createDataFrame(
        [(1, 1, "kult", "v", 5), (2, 1, "khipkhe", "v", 1)],
        ["lexeme_id", "lang_id", "spelling", "pos_code", "sense_count"],
    )
    sense = spark.createDataFrame(
        [(10, 1, 1, "take", "take", None), (11, 1, 2, "eat", "eat", None), (12, 1, 3, "carry", "carry", None),
         (13, 1, 4, "grasp (hold)", "grasp", "hold"), (14, 1, 5, "get", "get", None), (20, 2, 1, "eat", "eat", None)],
        ["sense_id", "lexeme_id", "sense_order", "gloss", "gloss_norm", "qualifier"],
    )
    docs = {r.sense_id: r.embed_text for r in build_sense_doc(sense, lexeme, pos).collect()}
    assert docs[11] == format_embed_text("verb", "eat", ["take", "carry", "grasp"])
    assert docs[20] == "verb: eat"
    assert docs[10] == "verb: take (eat, carry, grasp)"

    ranked = build_gloss_lookup(sense, lexeme).where("gloss_norm = 'eat'").orderBy("rank").collect()
    assert [(r.spelling, r.rank) for r in ranked] == [("khipkhe", 1), ("kult", 2)]


@pytest.mark.spark
def test_spark_grammar_snippet(spark):
    from app.pipeline.gold_spark import build_grammar_snippet

    rules = spark.createDataFrame(
        [
            (1, "VERB.PAST.1SG", "affix", ["verb", "past", "1sg", "agreement"],
             json.dumps({"pos": "verb", "features": {"tense": "past", "person_number": "1SG"},
                         "allomorphs": [{"if": "#V", "ipa": "ⁿd", "position": "prefix"}, {"else": True, "ipa": "ⁿdi", "position": "prefix"}]})),
            (1, "ORTHOGRAPHY", "orthography", ["orthography", "spelling"], json.dumps({"ipa_to_spelling": ORTHO, "conditions": {}})),
        ],
        ["lang_id", "rule_key", "kind", "concept_tags", "doc_json"],
    )
    snippets = {r.concept_tag: r for r in build_grammar_snippet(rules).collect()}
    assert snippets["past"].rule_keys == ["VERB.PAST.1SG"]
    assert "ndi- /ⁿdi-/" in snippets["past"].snippet
    assert snippets["orthography"].rule_keys == ["ORTHOGRAPHY"]


# ----------------------------------------------------------------- db + spark: the full pipeline on the real files


@pytest.fixture(scope="module")
def lake(tmp_path_factory):
    return tmp_path_factory.mktemp("lake")


@pytest.fixture(scope="module")
def pipeline_report(pg_params, lake):
    from app.pipeline.__main__ import run_pipeline

    return run_pipeline("yopowi", "Yopowi", CSV, VULGAR, data_dir=lake, conn_params=pg_params, embedder=FakeEmbedder(), today=dt.date(2026, 10, 10))


def _one(conn, sql, *args):
    with conn.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchone()[0]


@pytest.mark.db
@pytest.mark.spark
def test_pipeline_writes_all_layers(pipeline_report, lake):
    assert [s.name for s in pipeline_report.stages] == ["bronze", "silver", "silver_snapshot", "gold", "load_gold", "embed"]
    assert (lake / "bronze" / "yopowi" / "2026-10-10" / "manifest.json").exists()
    for table in ("lexeme", "sense", "derivation", "derivation_part", "grammar_rule", "pos", "lang"):
        assert (lake / "silver" / "yopowi" / f"{table}.parquet").exists(), table
    for table in ("sense_doc", "gloss_lookup", "grammar_snippet", "lexicon_stats"):
        assert (lake / "gold" / "yopowi" / table).is_dir(), table
    gold = pipeline_report.stage("gold").details
    assert gold["rows"]["sense_doc"] == 4402
    assert gold["partitions"] >= 1 and "seconds" in gold


@pytest.mark.db
@pytest.mark.spark
def test_gold_tables_loaded(pipeline_report, pg_conn):
    assert _one(pg_conn, "SELECT count(*) FROM gold.sense_doc") == 4402
    assert _one(pg_conn, "SELECT count(DISTINCT gloss_norm) FROM gold.gloss_lookup") == 3676
    with pg_conn.cursor() as cur:
        cur.execute("SELECT spelling, rank FROM gold.gloss_lookup WHERE gloss_norm='eat' ORDER BY rank")
        assert cur.fetchall() == [("khipkhe", 1), ("kult", 2)]
        cur.execute("SELECT d.embed_text FROM gold.sense_doc d JOIN lexeme x ON x.lexeme_id = d.lexeme_id WHERE x.spelling='khipkhe'")
        assert cur.fetchone()[0] == "verb: eat"
        cur.execute("SELECT snippet FROM gold.grammar_snippet WHERE concept_tag='past'")
        assert "ndi- /ⁿdi-/" in cur.fetchone()[0]
    assert _one(pg_conn, "SELECT sum(lexemes) FROM gold.lexicon_stats") == 3015


@pytest.mark.db
@pytest.mark.spark
def test_embed_job_is_idempotent_and_detects_changes(pipeline_report, pg_params, pg_conn):
    from app.pipeline.embed import embed_missing

    assert pipeline_report.stage("embed").details["embedded"] == 4402
    assert _one(pg_conn, "SELECT count(*) FROM sense_embedding WHERE model='fake-embed'") == 4402

    again = embed_missing("yopowi", FakeEmbedder(), conn_params=pg_params)
    assert again["embedded"] == 0

    with pg_conn.cursor() as cur:
        cur.execute("UPDATE gold.sense_doc SET embed_text = embed_text || ' (changed)', embed_hash = md5(embed_text || ' (changed)') WHERE sense_id = (SELECT min(sense_id) FROM gold.sense_doc)")
    pg_conn.commit()
    changed = embed_missing("yopowi", FakeEmbedder(), conn_params=pg_params)
    assert changed["embedded"] == 1

    with pg_conn.cursor() as cur:
        cur.execute("UPDATE gold.sense_doc SET embed_text = replace(embed_text, ' (changed)', ''), embed_hash = md5(replace(embed_text, ' (changed)', '')) WHERE embed_text LIKE '%% (changed)'")
    pg_conn.commit()
    assert embed_missing("yopowi", FakeEmbedder(), conn_params=pg_params)["embedded"] == 1


@pytest.mark.db
@pytest.mark.spark
def test_switching_embedding_model_re_embeds_and_never_mixes(pipeline_report, pg_params, pg_conn):
    """Gate 2: vectors are keyed by (sense_id, model). A new model gets its own full set; search reads only its own."""
    from app.pipeline.embed import embed_missing
    from app.services.vector_service import PgVectorSearcher

    model_b = type("FakeB", (FakeEmbedder,), {"model": "fake-embed-b"})()  # same vectors as fake-embed, other model id
    with pg_conn.cursor() as cur:
        cur.execute("DELETE FROM sense_embedding WHERE model = 'fake-embed-b'")
    pg_conn.commit()
    assert embed_missing("yopowi", model_b, conn_params=pg_params)["embedded"] == 4402
    assert embed_missing("yopowi", model_b, conn_params=pg_params)["embedded"] == 0
    assert _one(pg_conn, "SELECT count(*) FROM sense_embedding WHERE model='fake-embed'") == 4402
    assert _one(pg_conn, "SELECT count(*) FROM sense_embedding WHERE model='fake-embed-b'") == 4402

    with pg_conn.cursor() as cur:  # drop one sense for model B only; model A still has an identical vector for it
        cur.execute("""DELETE FROM sense_embedding WHERE model = 'fake-embed-b'
                       AND sense_id = (SELECT min(sense_id) FROM gold.sense_doc) RETURNING sense_id""")
        sense_id = cur.fetchone()[0]
        cur.execute("SELECT embed_text, lang_id FROM gold.sense_doc WHERE sense_id = %s", (sense_id,))
        text, lang_id = cur.fetchone()
    pg_conn.commit()
    connect = lambda: psycopg2.connect(**pg_params)  # noqa: E731
    searcher_b = PgVectorSearcher(connect, model_b, lang_id)
    assert searcher_b.count() == 4401
    assert sense_id not in {h.sense_id for h in searcher_b.search(text, top=50)}
    top_a = PgVectorSearcher(connect, FakeEmbedder(), lang_id).search(text, top=1)[0]
    assert top_a.sense_id == sense_id and top_a.similarity > 0.999
    assert embed_missing("yopowi", model_b, conn_params=pg_params)["embedded"] == 1  # the gap is filled on the next run


@pytest.mark.db
@pytest.mark.spark
def test_embed_rejects_wrong_dimension(pipeline_report, pg_params):
    from app.pipeline.embed import embed_missing

    with psycopg2.connect(**pg_params) as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM sense_embedding WHERE model='fake-512'")
    with pytest.raises(ValueError, match="768"):
        embed_missing("yopowi", type("E", (FakeEmbedder,), {"model": "fake-512"})(dim=512), conn_params=pg_params)


@pytest.mark.db
@pytest.mark.spark
def test_pipeline_rerun_skips_bronze_and_embeds_nothing(pipeline_report, pg_params, lake):
    from app.pipeline.__main__ import run_pipeline

    second = run_pipeline("yopowi", "Yopowi", CSV, VULGAR, data_dir=lake, conn_params=pg_params, embedder=FakeEmbedder(), today=dt.date(2026, 10, 11))
    assert second.stage("bronze").details["copied"] == []
    assert second.stage("silver").details["stale_removed"] == {"lexeme": 0, "derivation": 0, "grammar_rule": 0}
    assert second.stage("embed").details["embedded"] == 0
    assert second.stage("load_gold").details["sense_doc"] == 4402


# ----------------------------------------------------------------- live: real LM Studio embeddings


@pytest.mark.live
def test_live_embedding_dimension():
    from app.llm.embeddings import get_embedder

    embedder = get_embedder()
    [vector] = embedder.embed_documents(["eat"])
    assert len(vector) == int(os.environ.get("EMBEDDING_DIM", "768"))


@pytest.mark.live
@pytest.mark.db
def test_live_full_embed_run(pipeline_report, pg_params, pg_conn):
    from app.llm.embeddings import get_embedder
    from app.pipeline.embed import embed_missing

    embedder = get_embedder()
    result = embed_missing("yopowi", embedder, conn_params=pg_params)
    print(f"live embed: {result}")
    assert _one(pg_conn, "SELECT count(*) FROM sense_embedding WHERE model=%s", embedder.model) == 4402
    assert embed_missing("yopowi", embedder, conn_params=pg_params)["embedded"] == 0
