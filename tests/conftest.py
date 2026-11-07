import importlib.util
from pathlib import Path

# The spark container (requirements-spark.txt) has no app dependencies, so
# there only the Spark pipeline tests are collected.
if importlib.util.find_spec("fastapi") is None:
    collect_ignore = [p.name for p in Path(__file__).parent.glob("test_*.py") if not p.name.startswith("test_pipeline_")]
