"""Tests for db/init_db.py.

Prompt logic is tested without a database. The database tests DROP TABLES, so
they only run when RAEJ_TEST_DSN points at a throwaway database, e.g.
    RAEJ_TEST_DSN="host=localhost port=5432 user=admin password=changeme dbname=raej_test"
Never point it at the database you use for development.
"""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "db"))
import init_db as idb  # noqa: E402


def answers(*replies):
    it = iter(replies)
    return lambda _prompt: next(it)


# ---------------------------------------------------------------- prompts
def test_confirm_stop_by_default():
    assert idb.confirm_recreate({"lexeme": 5}, "appdb", answers("")) is False


def test_confirm_stop_explicit():
    assert idb.confirm_recreate({"lexeme": 5}, "appdb", answers("s")) is False


def test_confirm_wrong_db_name_stops():
    assert idb.confirm_recreate({"lexeme": 5}, "appdb", answers("r", "nope")) is False


def test_confirm_recreate_with_db_name():
    assert idb.confirm_recreate({"lexeme": 5}, "appdb", answers("r", "appdb")) is True


# ---------------------------------------------------------------- database
DSN = os.getenv("RAEJ_TEST_DSN")
db = pytest.mark.skipif(not DSN, reason="set RAEJ_TEST_DSN to a throwaway database")


@pytest.fixture
def conn():
    psycopg2 = pytest.importorskip("psycopg2")
    c = psycopg2.connect(DSN)
    _reset(c)
    yield c
    _reset(c)
    c.close()


def _reset(c):
    with c.cursor() as cur:
        cur.execute("DROP VIEW IF EXISTS v_gloss_candidates")
        for t in idb.NEW_TABLES + idb.OLD_TABLES:
            cur.execute(f'DROP TABLE IF EXISTS "{t}" CASCADE')
    c.commit()


def _tables(c, names):
    with c.cursor() as cur:
        return idb.existing_tables(cur, names)


def _make_old_tables(c):
    with c.cursor() as cur:
        cur.execute("CREATE TABLE dictionary (id int primary key)")
        cur.execute("CREATE TABLE language_glosses (id int, dictionary_id int references dictionary(id))")
        cur.execute("CREATE TABLE dict_2_gloss (id int, dictionary_id int references dictionary(id))")
    c.commit()


def _no_prompt(_):
    raise AssertionError("should not prompt")


@db
def test_fresh_db_creates_everything(conn):
    assert idb.init_db(conn, input_fn=_no_prompt, interactive=True) == 0
    assert _tables(conn, idb.NEW_TABLES) == list(idb.NEW_TABLES)
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM pos")
        assert cur.fetchone()[0] == len(idb.POS_SEED)


@db
def test_old_tables_dropped_without_prompt(conn):
    _make_old_tables(conn)
    assert idb.init_db(conn, input_fn=_no_prompt, interactive=True) == 0
    assert _tables(conn, idb.OLD_TABLES) == []
    assert _tables(conn, idb.NEW_TABLES) == list(idb.NEW_TABLES)


@db
def test_stop_makes_no_changes(conn):
    idb.init_db(conn, assume_yes=True)
    _make_old_tables(conn)
    with conn.cursor() as cur:
        cur.execute("INSERT INTO lang (code, name) VALUES ('xx', 'Test')")
    conn.commit()

    assert idb.init_db(conn, input_fn=answers("s"), interactive=True) == 1
    assert _tables(conn, idb.OLD_TABLES) == list(idb.OLD_TABLES)  # not even cleanup
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM lang")
        assert cur.fetchone()[0] == 1


@db
def test_confirmed_recreate_wipes_data(conn):
    idb.init_db(conn, assume_yes=True)
    with conn.cursor() as cur:
        cur.execute("INSERT INTO lang (code, name) VALUES ('xx', 'Test')")
    conn.commit()
    dbname = conn.get_dsn_parameters()["dbname"]

    assert idb.init_db(conn, input_fn=answers("r", dbname), interactive=True) == 0
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM lang")
        assert cur.fetchone()[0] == 0
        cur.execute("SELECT count(*) FROM pos")
        assert cur.fetchone()[0] == len(idb.POS_SEED)


@db
def test_non_interactive_without_yes_stops(conn):
    idb.init_db(conn, assume_yes=True)
    assert idb.init_db(conn, input_fn=_no_prompt, interactive=False) == 1


@db
def test_yes_flag_recreates_without_prompt(conn):
    idb.init_db(conn, assume_yes=True)
    assert idb.init_db(conn, assume_yes=True, input_fn=_no_prompt, interactive=False) == 0
