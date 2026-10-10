import importlib
import os
import subprocess

import pytest

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("module", ["pyspark", "spacy", "langchain_openai", "psycopg2", "pandas", "pyarrow", "rapidfuzz", "httpx"])
def test_runtime_module_imports(module):
    importlib.import_module(module)


def test_spacy_english_model_installed():
    import spacy

    assert spacy.load("en_core_web_sm")("ate")[0].lemma_ == "eat"


def test_java_available_for_spark():
    result = subprocess.run(["java", "-version"], capture_output=True, text=True)
    assert result.returncode == 0
    assert "version" in result.stderr


def test_java_home_set():
    java_home = os.environ.get("JAVA_HOME")
    assert java_home and os.path.isdir(java_home)
