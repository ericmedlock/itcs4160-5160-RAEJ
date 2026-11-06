"""SCRUM-126: app/db.py loads .env, and variables already set in the environment win. No real database."""

import functools

import dotenv

from app import db


def test_connect_loads_dotenv_without_overriding_the_environment(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("POSTGRES_HOST=from-dotenv\nPOSTGRES_DB=dotenv_db\nPOSTGRES_PORT=6543\n")
    monkeypatch.setenv("POSTGRES_HOST", "already-set")
    monkeypatch.delenv("POSTGRES_DB", raising=False)
    monkeypatch.delenv("POSTGRES_PORT", raising=False)
    # The real python-dotenv loader, pointed at the temp file instead of the repo's .env.
    monkeypatch.setattr(db, "load_dotenv", functools.partial(dotenv.load_dotenv, env_file))
    seen = {}
    monkeypatch.setattr(db.psycopg2, "connect", lambda **kwargs: seen.update(kwargs))

    db.connect()

    assert seen["host"] == "already-set"  # environment wins
    assert seen["dbname"] == "dotenv_db" and seen["port"] == 6543  # filled in from .env
