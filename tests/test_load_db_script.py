"""SCRUM-126: db/load_db.sh options (parsed before any database access). The embedding
step itself needs Postgres and an embedding server; it is checked by hand (see the PR)."""

import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "db" / "load_db.sh"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")


def _run(*args):
    return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True, timeout=30)


def test_help_documents_embedding_by_default_and_the_flags():
    out = _run("--help")

    assert out.returncode == 0
    assert "--no-embed" in out.stdout and "--embed" in out.stdout
    assert "fewer vectors than there are senses" in out.stdout
    assert "Translation still works" in out.stdout or "translation still works" in out.stdout
    assert "set -euo pipefail" not in out.stdout  # help stops at the header


def test_unknown_option_lists_no_embed():
    out = _run("--bogus")

    assert out.returncode == 2 and "--no-embed" in out.stderr


def test_check_and_rebuild_still_refused_together():
    assert _run("--check", "--rebuild").returncode == 2
