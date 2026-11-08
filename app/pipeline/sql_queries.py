"""
Spark SQL over the Silver and Gold tables (SCRUM-110).

    python -m app.pipeline.sql_queries --lang-code yopowi

Registers the tables as temp views (lexeme, sense, derivation,
derivation_part from Silver; pos_features, lexicon_stats from Gold), runs
each query in QUERIES with spark.sql() and writes the queries with their
output to evaluation/results/sprint4/spark_sql.md. Run Gold first
(python -m app.pipeline run --lang-code yopowi --layers gold).
"""

import argparse
from datetime import datetime, timezone

from pyspark.sql import SparkSession

from app.pipeline.gold import read_silver
from app.pipeline.spark import REPO_ROOT, output_root, spark_session

SPARK_SQL_MD = REPO_ROOT / "evaluation" / "results" / "sprint4" / "spark_sql.md"
GOLD_TABLES = ("pos_features", "lexicon_stats")
TOP = 15

QUERIES = [
    (
        "Which parts of speech have the most meanings per word (polysemy by POS)?",
        """
SELECT pos_code, words, meanings, avg_meanings_per_word
FROM lexicon_stats
ORDER BY avg_meanings_per_word DESC, words DESC
""",
    ),
    (
        "How many English glosses map to more than one Yopowi word, and which have the most?",
        f"""
WITH shared AS (
    SELECT s.gloss_norm,
           count(DISTINCT s.lexeme_id) AS yopowi_words,
           concat_ws(', ', sort_array(collect_set(x.spelling))) AS spellings
    FROM sense AS s
    JOIN lexeme AS x ON x.lexeme_id = s.lexeme_id
    GROUP BY s.gloss_norm
    HAVING count(DISTINCT s.lexeme_id) > 1
)
SELECT gloss_norm, yopowi_words, spellings,
       count(*) OVER () AS glosses_with_several_words
FROM shared
ORDER BY yopowi_words DESC, gloss_norm
LIMIT {TOP}
""",
    ),
    (
        "Which affixes build the most derived words?",
        f"""
SELECT p.ref_text AS affix,
       count(DISTINCT d.derived_lexeme_id) AS derived_words,
       concat_ws(', ', slice(sort_array(collect_set(x.spelling)), 1, 5)) AS examples
FROM derivation_part AS p
JOIN derivation AS d ON d.derivation_id = p.derivation_id
JOIN lexeme AS x ON x.lexeme_id = d.derived_lexeme_id
WHERE p.part_kind = 'affix'
GROUP BY p.ref_text
ORDER BY derived_words DESC, affix
LIMIT {TOP}
""",
    ),
]


def register_views(spark: SparkSession, lang_code: str, out_root=None, in_root=None) -> None:
    for name, df in read_silver(spark, lang_code, out_root, in_root).items():
        df.createOrReplaceTempView(name)
    gold = output_root(out_root) / "gold" / lang_code
    missing = [t for t in GOLD_TABLES if not (gold / t).is_dir()]
    if missing:
        raise FileNotFoundError(f"Gold table(s) {', '.join(missing)} not in {gold}: run the gold layer first")
    for name in GOLD_TABLES:
        spark.read.parquet(str(gold / name)).createOrReplaceTempView(name)


def run_sql_queries(lang_code, spark, out_root=None, in_root=None, md_path=None) -> list[dict]:
    """Run QUERIES; writes them and their output to md_path (default SPARK_SQL_MD).

    Returns one dict per query: question, sql, columns, rows (lists of values).
    """
    register_views(spark, lang_code, out_root, in_root)
    results = []
    for question, sql in QUERIES:
        df = spark.sql(sql)
        results.append({"question": question, "sql": sql.strip(), "columns": df.columns,
                        "rows": [list(row) for row in df.collect()]})
    path = md_path or SPARK_SQL_MD
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(markdown(lang_code, results), encoding="utf-8")
    return results


def markdown(lang_code: str, results: list[dict]) -> str:
    lines = [
        "# Spark SQL queries (SCRUM-110)",
        "",
        f"Language `{lang_code}`, run {datetime.now(timezone.utc).isoformat(timespec='seconds')}, "
        f"with `python -m app.pipeline.sql_queries --lang-code {lang_code}`.",
        "Views: `lexeme`, `sense`, `derivation`, `derivation_part` (Silver); "
        "`pos_features`, `lexicon_stats` (Gold).",
    ]
    for i, r in enumerate(results, start=1):
        lines += ["", f"## {i}. {r['question']}", "", "```sql", r["sql"], "```", "",
                  "| " + " | ".join(r["columns"]) + " |", "|" + "---|" * len(r["columns"])]
        lines += ["| " + " | ".join(_cell(v) for v in row) + " |" for row in r["rows"]]
        lines += ["", f"{len(r['rows'])} row(s)."]
    return "\n".join(lines) + "\n"


def _cell(value) -> str:
    return "" if value is None else str(value).replace("|", "\\|")


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.pipeline.sql_queries")
    parser.add_argument("--lang-code", required=True)
    args = parser.parse_args(argv)
    spark = spark_session(f"raej-sql-{args.lang_code}")
    try:
        results = run_sql_queries(args.lang_code, spark)
    finally:
        spark.stop()
    for r in results:
        print(f"{r['question']}  ({len(r['rows'])} rows)")
    print(f"\nWrote {SPARK_SQL_MD.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
