"""
Silver layer (SCRUM-109): the source files parsed, cleaned and joined.

    <out_root>/silver/<lang_code>/<table>/   Parquet, mode overwrite

Tables, columns as in db/postgres_schema.sql (lang_id left out: no Postgres here):
  lexeme           dictionary + supplement words, source = vulgar / supplement
  sense            one row per English meaning
  derivation       one recipe per derived word
  derivation_part  recipe parts, base_lexeme_id joined to lexeme
  grammar_rule     parsed rules + collisions + conventions, doc as a JSON string

The app.ingestion parse functions read the source files (input root, default
data/conlang/) as run_ingestion.py calls them; the cleaning and joins are Spark.
IDs are numbered in load order, as in a freshly loaded database.
"""

import json

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

from app.ingestion.load_conventions import read_conventions
from app.ingestion.parse_dictionary import parse_derivations, parse_dictionary_source, prepare_supplement
from app.ingestion.parse_grammar import compute_collisions, parse_grammar_source
from app.pipeline.bronze import SOURCES
from app.pipeline.spark import input_root, output_root
from db.init_db import POS_SEED

RAW_LEXEME = T.StructType([
    T.StructField("row_no", T.LongType()),  # load order: dictionary first, then supplement
    T.StructField("spelling", T.StringType()),
    T.StructField("ipa", T.StringType()),
    T.StructField("pos_code", T.StringType()),
    T.StructField("raw_english", T.StringType()),
    T.StructField("source", T.StringType()),
    T.StructField("source_row_hash", T.StringType()),
])
RAW_SENSE = T.StructType([
    T.StructField("row_no", T.LongType()),
    T.StructField("sense_order", T.IntegerType()),
    T.StructField("gloss", T.StringType()),
    T.StructField("gloss_norm", T.StringType()),
    T.StructField("qualifier", T.StringType()),
])
RAW_DERIVATION = T.StructType([
    T.StructField("recipe_no", T.LongType()),
    T.StructField("derived_row_no", T.LongType()),
    T.StructField("english_head", T.StringType()),
    T.StructField("recipe", T.StringType()),
])
RAW_PART = T.StructType([
    T.StructField("recipe_no", T.LongType()),
    T.StructField("part_order", T.IntegerType()),
    T.StructField("part_kind", T.StringType()),
    T.StructField("base_row_no", T.LongType()),
    T.StructField("ref_text", T.StringType()),
])
RAW_RULE = T.StructType([
    T.StructField("rule_no", T.LongType()),
    T.StructField("rule_key", T.StringType()),
    T.StructField("kind", T.StringType()),
    T.StructField("concept_tags", T.ArrayType(T.StringType())),
    T.StructField("doc", T.StringType()),
    T.StructField("source_hash", T.StringType()),
])


def parse_sources(lang_code: str, in_root=None) -> dict[str, list]:
    """Rows for the raw DataFrames, from the parse functions on the source files."""
    files = SOURCES[lang_code]
    root = input_root(in_root)
    dictionary = parse_dictionary_source(root / files["dictionary"], lang_code)
    supplement_path = root / files["supplement"]
    supplement = []
    if supplement_path.is_file():
        supplement, _ = prepare_supplement(parse_dictionary_source(supplement_path, lang_code), dictionary)

    lexemes, senses, words = [], [], []
    for row_no, entry in enumerate(dictionary + supplement, start=1):
        source = "vulgar" if row_no <= len(dictionary) else "supplement"
        lexemes.append((row_no, entry.spelling, entry.ipa, entry.pos_code, entry.raw_english,
                        source, entry.source_row_hash))
        senses += [(row_no, s.sense_order, s.gloss, s.gloss_norm, s.qualifier) for s in entry.senses]
        words.append({"lexeme_id": row_no, "spelling": entry.spelling, "ipa": entry.ipa,
                      "pos_code": entry.pos_code, "senses": entry.senses, "source": source})

    # run_ingestion matches derivations against the dictionary words only.
    vulgar_path = root / files["vulgar_lines"]
    derivations, _ = parse_derivations(vulgar_path, [w for w in words if w["source"] == "vulgar"])
    derivation_rows, part_rows = [], []
    for recipe_no, d in enumerate(derivations, start=1):
        derivation_rows.append((recipe_no, d["derived_lexeme_id"], d["english_head"], d["recipe"]))
        part_rows += [(recipe_no, p["part_order"], p["part_kind"], p["base_lexeme_id"], p["ref_text"])
                      for p in d["parts"]]

    # Grammar: parsed rules, affix forms that are also words (all words), then the conventions.
    rules = parse_grammar_source(vulgar_path, lang_code)
    rules += compute_collisions(rules, words)
    rules += read_conventions(root / files["conventions"])[1]
    rule_rows = [(rule_no, r.rule_key, r.kind, list(r.concept_tags), json.dumps(r.doc, ensure_ascii=False),
                  r.source_hash) for rule_no, r in enumerate(rules, start=1)]

    return {"lexeme": lexemes, "sense": senses, "derivation": derivation_rows,
            "derivation_part": part_rows, "grammar_rule": rule_rows}


def is_blank(column: str):
    return F.trim(F.coalesce(F.col(column), F.lit(""))) == ""


def first_by(df: DataFrame, key: str, order: str) -> DataFrame:
    """Keep the first row (lowest `order`) of each `key`."""
    window = Window.partitionBy(key).orderBy(order)
    return df.withColumn("_n", F.row_number().over(window)).where("_n = 1").drop("_n")


def clean_senses(sense: DataFrame) -> DataFrame:
    """Drop empty glosses; trim and lower-case the gloss_norm lookup key."""
    return sense.where(~is_blank("gloss")).withColumn("gloss_norm", F.lower(F.trim("gloss_norm")))


def number_rows(df: DataFrame, id_column: str, *order: str) -> DataFrame:
    """Add id_column = 1, 2, ... in `order` (single partition; the tables are small)."""
    return df.withColumn(id_column, F.row_number().over(Window.orderBy(*order)).cast("long"))


def build_silver(spark: SparkSession, raw: dict[str, list]) -> tuple[dict[str, DataFrame], dict[str, int]]:
    """Clean and join the raw rows; returns the Silver tables and the dropped-row counts."""
    raw_lexeme = spark.createDataFrame(raw["lexeme"], RAW_LEXEME)
    raw_sense = spark.createDataFrame(raw["sense"], RAW_SENSE)
    pos = spark.createDataFrame([(code,) for code, _, _ in POS_SEED], "pos_code string")
    dropped = {}

    lexeme = raw_lexeme.where(~is_blank("spelling"))
    dropped["lexeme: empty spelling"] = raw_lexeme.count() - lexeme.count()
    known = lexeme.join(pos, "pos_code", "left_semi")
    dropped["lexeme: unknown part of speech"] = lexeme.count() - known.count()
    lexeme = first_by(known, "source_row_hash", "row_no")
    dropped["lexeme: duplicate source_row_hash"] = known.count() - lexeme.count()

    sense = clean_senses(raw_sense)
    dropped["sense: empty gloss"] = raw_sense.count() - sense.count()
    kept = sense.join(lexeme.select("row_no"), "row_no", "left_semi")
    dropped["sense: word dropped"] = sense.count() - kept.count()

    # sense_count from the cleaned senses; a word left without senses is dropped.
    counts = kept.groupBy("row_no").agg(F.count("*").cast("int").alias("sense_count"))
    with_senses = lexeme.join(counts, "row_no")
    dropped["lexeme: no senses left"] = lexeme.count() - with_senses.count()
    lexeme = number_rows(with_senses, "lexeme_id", "row_no")
    ids = lexeme.select("row_no", "lexeme_id")

    sense = number_rows(kept.join(ids, "row_no"), "sense_id", "lexeme_id", "sense_order")

    # Derivations: map the parser's row numbers to lexeme_id; parts join to their base words.
    raw_derivation = spark.createDataFrame(raw["derivation"], RAW_DERIVATION)
    derivation = raw_derivation.join(
        ids.withColumnRenamed("row_no", "derived_row_no").withColumnRenamed("lexeme_id", "derived_lexeme_id"),
        "derived_row_no",
    )
    dropped["derivation: word dropped"] = raw_derivation.count() - derivation.count()
    derivation = number_rows(derivation, "derivation_id", "recipe_no")
    derivation_part = (
        spark.createDataFrame(raw["derivation_part"], RAW_PART)
        .join(derivation.select("recipe_no", "derivation_id"), "recipe_no")
        .join(ids.withColumnRenamed("row_no", "base_row_no").withColumnRenamed("lexeme_id", "base_lexeme_id"),
              "base_row_no", "left")
    )

    derived = derivation.select(F.col("derived_lexeme_id").alias("lexeme_id"), F.lit(True).alias("is_derived"))
    lexeme = (
        lexeme.join(derived.distinct(), "lexeme_id", "left")
        .withColumn("is_derived", F.coalesce("is_derived", F.lit(False)))
        .withColumn("is_polysemous_hub", F.col("sense_count") >= 10)
    )

    raw_rule = spark.createDataFrame(raw["grammar_rule"], RAW_RULE)
    grammar_rule = first_by(raw_rule, "rule_key", "rule_no")
    dropped["grammar_rule: duplicate rule_key"] = raw_rule.count() - grammar_rule.count()
    grammar_rule = number_rows(grammar_rule, "rule_id", "rule_no")

    tables = {
        "lexeme": lexeme.select("lexeme_id", "spelling", "ipa", "pos_code", "raw_english", "sense_count",
                                "is_polysemous_hub", "is_derived", "source", "source_row_hash"),
        "sense": sense.select("sense_id", "lexeme_id", "sense_order", "gloss", "gloss_norm", "qualifier"),
        "derivation": derivation.select("derivation_id", "derived_lexeme_id", "english_head", "recipe"),
        "derivation_part": derivation_part.select("derivation_id", "part_order", "part_kind",
                                                  "base_lexeme_id", "ref_text"),
        "grammar_rule": grammar_rule.select("rule_id", "rule_key", "kind", "concept_tags", "doc", "source_hash"),
    }
    return tables, dropped


def run_silver(lang_code, spark, out_root=None, in_root=None) -> dict[str, int]:
    """Write the Silver tables of `lang_code`; returns table name -> rows written.

    out_root / in_root default to SPARK_OUTPUT_ROOT / SPARK_INPUT_ROOT, else
    data/spark and data/conlang.
    """
    tables, dropped = build_silver(spark, parse_sources(lang_code, in_root))
    print("Silver: dropped rows")
    for reason, n in dropped.items():
        print(f"  {reason:<36} {n:>5}")

    out_dir = output_root(out_root) / "silver" / lang_code
    counts = {}
    for name, df in tables.items():
        target = out_dir / name
        df.write.mode("overwrite").parquet(str(target))
        counts[name] = spark.read.parquet(str(target)).count()
    return counts
