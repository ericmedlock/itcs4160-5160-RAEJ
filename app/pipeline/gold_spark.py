"""Gold layer: PySpark job that turns the Silver Parquet snapshot into AI-ready tables.

Reads data/silver/<lang>/*.parquet and writes data/gold/<lang>/<table>/ (Parquet):
  sense_doc        one embedding document per sense (window function over each lexeme's senses)
  gloss_lookup     gloss_norm -> ranked candidate lexemes (join + window rank)
  grammar_snippet  concept tag -> compact rule text with IPA and spelled forms (explode + group by)
  lexicon_stats    lexeme/sense aggregates by POS and polysemy bucket
"""

import json
import os
import time
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

from app.grammar_text import render_rule
from app.pipeline.formatting import MAX_SIBLINGS

GOLD_TABLES = ("sense_doc", "gloss_lookup", "grammar_snippet", "lexicon_stats")


def spark_session(master: str | None = None) -> SparkSession:
    spark = (
        SparkSession.builder.master(master or os.environ.get("SPARK_MASTER", "local[*]"))
        .appName("raej-gold")
        .config("spark.sql.shuffle.partitions", os.environ.get("SPARK_SHUFFLE_PARTITIONS", "8"))
        .config("spark.ui.showConsoleProgress", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    return spark


def build_sense_doc(sense: DataFrame, lexeme: DataFrame, pos: DataFrame) -> DataFrame:
    whole_lexeme = Window.partitionBy("lexeme_id").orderBy("sense_order").rowsBetween(Window.unboundedPreceding, Window.unboundedFollowing)
    with_siblings = sense.withColumn(
        "all_senses", F.array_sort(F.collect_list(F.struct("sense_order", "gloss_norm")).over(whole_lexeme))
    ).withColumn(
        "siblings",
        F.expr(f"slice(transform(filter(all_senses, x -> x.sense_order != sense_order), x -> x.gloss_norm), 1, {MAX_SIBLINGS})"),
    )
    joined = with_siblings.join(lexeme.select("lexeme_id", "lang_id", "pos_code"), "lexeme_id").join(pos.select("pos_code", "label"), "pos_code")
    embed_text = F.concat(
        F.col("label"), F.lit(": "), F.col("gloss"),
        F.when(F.size("siblings") > 0, F.concat(F.lit(" ("), F.array_join("siblings", ", "), F.lit(")"))).otherwise(F.lit("")),
    )
    return joined.select("sense_id", "lexeme_id", "lang_id", embed_text.alias("embed_text")).withColumn("embed_hash", F.md5("embed_text"))


def build_gloss_lookup(sense: DataFrame, lexeme: DataFrame) -> DataFrame:
    joined = sense.join(lexeme.select("lexeme_id", "lang_id", "spelling", "pos_code", "sense_count"), "lexeme_id")
    first_sense = Window.partitionBy("lang_id", "gloss_norm", "lexeme_id").orderBy("sense_order")
    one_per_lexeme = joined.withColumn("_n", F.row_number().over(first_sense)).where("_n = 1").drop("_n")
    ranking = Window.partitionBy("lang_id", "gloss_norm").orderBy("sense_count", "lexeme_id")
    return one_per_lexeme.withColumn("rank", F.row_number().over(ranking)).select(
        "lang_id", "gloss_norm", "rank", "lexeme_id", "sense_id", "spelling", "pos_code", "sense_count", "qualifier"
    )


def build_grammar_snippet(rules: DataFrame) -> DataFrame:
    ortho = {
        row.lang_id: json.loads(row.doc_json)["ipa_to_spelling"]
        for row in rules.where("kind = 'orthography'").select("lang_id", "doc_json").collect()
    }

    @F.udf(T.StringType())
    def rule_text(lang_id, rule_key, kind, doc_json):
        return render_rule(rule_key, kind, json.loads(doc_json), ortho.get(lang_id, []))

    texts = rules.withColumn("text", rule_text("lang_id", "rule_key", "kind", "doc_json"))
    exploded = texts.withColumn("concept_tag", F.explode("concept_tags"))
    grouped = exploded.groupBy("lang_id", "concept_tag").agg(F.array_sort(F.collect_list(F.struct("rule_key", "text"))).alias("items"))
    return grouped.select(
        "lang_id", "concept_tag",
        F.expr("transform(items, x -> x.rule_key)").alias("rule_keys"),
        F.array_join(F.expr("transform(items, x -> x.text)"), "\n").alias("snippet"),
    )


def build_lexicon_stats(lexeme: DataFrame) -> DataFrame:
    bucket = (
        F.when(F.col("sense_count") <= 1, "1")
        .when(F.col("sense_count") <= 3, "2-3")
        .when(F.col("sense_count") <= 9, "4-9")
        .otherwise("10+")
    )
    return lexeme.withColumn("polysemy_bucket", bucket).groupBy("lang_id", "pos_code", "polysemy_bucket").agg(
        F.count("*").cast("int").alias("lexemes"),
        F.sum("sense_count").cast("int").alias("senses"),
        F.round(F.avg("sense_count"), 2).alias("avg_senses"),
    )


def run_gold(lang_code: str, data_dir: Path, master: str | None = None) -> dict:
    silver = (Path(data_dir) / "silver" / lang_code).resolve()
    gold = (Path(data_dir) / "gold" / lang_code).resolve()
    started = time.perf_counter()
    owns_session = SparkSession.getActiveSession() is None
    spark = spark_session(master)
    try:
        read = lambda name: spark.read.parquet(str(silver / f"{name}.parquet"))  # noqa: E731
        lexeme, sense, pos, rules = read("lexeme"), read("sense"), read("pos"), read("grammar_rule")
        outputs = {
            "sense_doc": build_sense_doc(sense, lexeme, pos),
            "gloss_lookup": build_gloss_lookup(sense, lexeme),
            "grammar_snippet": build_grammar_snippet(rules),
            "lexicon_stats": build_lexicon_stats(lexeme),
        }
        # Explicit count: repartition by column alone collapses to one partition when there is one language.
        partitions = int(spark.conf.get("spark.sql.shuffle.partitions"))
        rows, seconds, part_files = {}, {}, {}
        for name, frame in outputs.items():
            t0 = time.perf_counter()
            frame = frame.repartition(partitions, "lang_id")
            frame.write.mode("overwrite").parquet(str(gold / name))
            seconds[name] = round(time.perf_counter() - t0, 2)
            rows[name] = spark.read.parquet(str(gold / name)).count()
            part_files[name] = len(list((gold / name).glob("part-*.parquet")))
        return {
            "rows": rows,
            "seconds": seconds,
            "total_seconds": round(time.perf_counter() - started, 2),
            "partitions": partitions,
            "part_files": part_files,
            "spark_version": spark.version,
            "master": spark.sparkContext.master,
            "spark_ui": spark.sparkContext.uiWebUrl,
        }
    finally:
        if owns_session:
            spark.stop()
