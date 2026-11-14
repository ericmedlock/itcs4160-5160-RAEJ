"""
Gold layer (SCRUM-110): model-ready and summary tables built from Silver.

    <out_root>/gold/<lang_code>/pos_features/    one row per noun, verb or adjective
    <out_root>/gold/<lang_code>/lexicon_stats/   one row per part of speech
    <out_root>/gold/<lang_code>/word_language/   one row per single word, Yopowi or English

pos_features (Gold summary dataset, used by the Gold tests):
  lexeme_id, spelling, ipa, spelling_length, sense_count (counted from sense),
  source, label (= pos_code; only n, v, adj, the classes with enough words).
lexicon_stats: pos_code, words, meanings, avg_meanings_per_word, over all lexemes.
word_language (input to the Spark ML word-language classifier, SCRUM-134):
  word, label (`lang_code` from lexeme spellings, 'english' from sense glosses).
  Words found in both lists are dropped, so no word has two labels.

Silver is read from <out_root>/silver/<lang_code>/<table>/ (SCRUM-109). Until
that exists, read_silver() builds the same tables from the app.ingestion
parse functions on the source files, so Gold isn't blocked.
"""

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql import types as T

from app.pipeline.bronze import SOURCES
from app.pipeline.spark import input_root, output_root

SILVER_TABLES = ("lexeme", "sense", "derivation", "derivation_part")
POS_LABELS = ("n", "v", "adj")

# Columns as in db/postgres_schema.sql (lang_id and the generated
# is_polysemous_hub aren't needed here, so the temporary input leaves them out).
SCHEMAS = {
    "lexeme": T.StructType([
        T.StructField("lexeme_id", T.LongType(), False),
        T.StructField("spelling", T.StringType(), False),
        T.StructField("ipa", T.StringType(), False),
        T.StructField("pos_code", T.StringType(), False),
        T.StructField("raw_english", T.StringType(), False),
        T.StructField("sense_count", T.IntegerType(), False),
        T.StructField("is_derived", T.BooleanType(), False),
        T.StructField("source", T.StringType(), False),
        T.StructField("source_row_hash", T.StringType(), False),
    ]),
    "sense": T.StructType([
        T.StructField("sense_id", T.LongType(), False),
        T.StructField("lexeme_id", T.LongType(), False),
        T.StructField("sense_order", T.IntegerType(), False),
        T.StructField("gloss", T.StringType(), False),
        T.StructField("gloss_norm", T.StringType(), False),
        T.StructField("qualifier", T.StringType(), True),
    ]),
    "derivation": T.StructType([
        T.StructField("derivation_id", T.LongType(), False),
        T.StructField("derived_lexeme_id", T.LongType(), False),
        T.StructField("english_head", T.StringType(), False),
        T.StructField("recipe", T.StringType(), False),
    ]),
    "derivation_part": T.StructType([
        T.StructField("derivation_id", T.LongType(), False),
        T.StructField("part_order", T.IntegerType(), False),
        T.StructField("part_kind", T.StringType(), False),
        T.StructField("base_lexeme_id", T.LongType(), True),
        T.StructField("ref_text", T.StringType(), False),
    ]),
}


def read_silver(spark: SparkSession, lang_code: str, out_root=None, in_root=None) -> dict[str, DataFrame]:
    """The Silver tables of `lang_code`: Parquet if SCRUM-109 wrote it, else the temporary input."""
    silver = output_root(out_root) / "silver" / lang_code
    if all((silver / table).is_dir() for table in SILVER_TABLES):
        return {table: spark.read.parquet(str(silver / table)) for table in SILVER_TABLES}
    print(f"Silver not found in {silver}; using a temporary input from the source files (until SCRUM-109).")
    return silver_from_sources(spark, lang_code, in_root)


def silver_from_sources(spark: SparkSession, lang_code: str, in_root=None) -> dict[str, DataFrame]:
    """Temporary Silver input (until SCRUM-109): the app.ingestion parse functions, called as
    run_ingestion.py calls them. IDs are numbered in load order, as in a freshly loaded database."""
    from app.ingestion.parse_dictionary import parse_dictionary_source, parse_derivations, prepare_supplement

    files = SOURCES[lang_code]
    root = input_root(in_root)
    dictionary = parse_dictionary_source(root / files["dictionary"], lang_code)
    supplement_path = root / files["supplement"]
    supplement = []
    if supplement_path.is_file():
        supplement, _ = prepare_supplement(parse_dictionary_source(supplement_path, lang_code), dictionary)

    lexemes, senses, words = [], [], []
    for lexeme_id, entry in enumerate(dictionary + supplement, start=1):
        source = "vulgar" if lexeme_id <= len(dictionary) else "supplement"
        lexemes.append([lexeme_id, entry.spelling, entry.ipa, entry.pos_code, entry.raw_english,
                        entry.sense_count, False, source, entry.source_row_hash])
        senses += [[len(senses) + i, lexeme_id, s.sense_order, s.gloss, s.gloss_norm, s.qualifier]
                   for i, s in enumerate(entry.senses, start=1)]
        if source == "vulgar":  # run_ingestion matches derivations against the dictionary only
            words.append({"lexeme_id": lexeme_id, "spelling": entry.spelling, "ipa": entry.ipa,
                          "pos_code": entry.pos_code, "senses": entry.senses})

    derivations, _ = parse_derivations(root / files["vulgar_lines"], words)
    derivation_rows, part_rows = [], []
    for derivation_id, d in enumerate(derivations, start=1):
        derivation_rows.append([derivation_id, d["derived_lexeme_id"], d["english_head"], d["recipe"]])
        part_rows += [[derivation_id, p["part_order"], p["part_kind"], p["base_lexeme_id"], p["ref_text"]]
                      for p in d["parts"]]
    derived = {row[1] for row in derivation_rows}
    for row in lexemes:
        row[6] = row[0] in derived

    rows = {"lexeme": lexemes, "sense": senses, "derivation": derivation_rows, "derivation_part": part_rows}
    return {table: spark.createDataFrame(rows[table], SCHEMAS[table]) for table in SILVER_TABLES}


def senses_per_lexeme(sense: DataFrame) -> DataFrame:
    return sense.groupBy("lexeme_id").agg(F.count("*").alias("sense_count"))


def build_pos_features(lexeme: DataFrame, sense: DataFrame) -> DataFrame:
    return (
        lexeme.where(F.col("pos_code").isin(*POS_LABELS))
        .select("lexeme_id", "spelling", "ipa", "source", "pos_code")
        .join(senses_per_lexeme(sense), "lexeme_id", "left")
        .select(
            "lexeme_id",
            "spelling",
            "ipa",
            F.length("spelling").alias("spelling_length"),
            F.coalesce("sense_count", F.lit(0)).cast("int").alias("sense_count"),
            "source",
            F.col("pos_code").alias("label"),
        )
    )


def build_lexicon_stats(lexeme: DataFrame, sense: DataFrame) -> DataFrame:
    per_word = lexeme.select("lexeme_id", "pos_code").join(senses_per_lexeme(sense), "lexeme_id", "left")
    return (
        per_word.groupBy("pos_code")
        .agg(F.count("*").alias("words"), F.sum(F.coalesce("sense_count", F.lit(0))).alias("meanings"))
        .withColumn("avg_meanings_per_word", F.round(F.col("meanings") / F.col("words"), 3))
        .orderBy(F.desc("words"), "pos_code")
    )


def build_word_language(lexeme: DataFrame, sense: DataFrame, lang_code: str) -> DataFrame:
    yopowi = (
        lexeme.select(F.lower("spelling").alias("word"))
        .where(F.col("word").rlike("^[a-z]+$"))
        .distinct()
    )
    english = (
        sense.select(F.explode(F.split(F.lower("gloss_norm"), "[^a-z]+")).alias("word"))
        .where(F.length("word") >= 2)
        .distinct()
    )
    shared = yopowi.join(english, "word")
    return (
        yopowi.join(shared, "word", "left_anti").withColumn("label", F.lit(lang_code))
        .unionByName(english.join(shared, "word", "left_anti").withColumn("label", F.lit("english")))
    )


def run_gold(lang_code, spark, out_root=None, in_root=None) -> dict[str, int]:
    """Write pos_features, lexicon_stats and word_language for `lang_code`; returns table name -> rows written.

    out_root / in_root default to SPARK_OUTPUT_ROOT / SPARK_INPUT_ROOT, else
    data/spark and data/conlang.
    """
    silver = read_silver(spark, lang_code, out_root, in_root)
    out_dir = output_root(out_root) / "gold" / lang_code
    tables = {
        "pos_features": build_pos_features(silver["lexeme"], silver["sense"]),
        "lexicon_stats": build_lexicon_stats(silver["lexeme"], silver["sense"]),
        "word_language": build_word_language(silver["lexeme"], silver["sense"], lang_code),
    }
    counts = {}
    for name, df in tables.items():
        target = out_dir / name
        df.write.mode("overwrite").parquet(str(target))
        counts[name] = spark.read.parquet(str(target)).count()
    return counts
