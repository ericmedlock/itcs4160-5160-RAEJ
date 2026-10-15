"""Tests for db/init_db.py (team version on main, merged in Gate 1).

Default (what `docker compose up` runs every time): apply the schema in place, never drop current tables.
`--recreate` (asks twice) / `--yes` (no prompts) keep the team's drop-and-re-create behaviour.

Prompt logic is tested without a database. Database tests use their own throwaway database
(created and dropped here), never the session test database or the app database.
"""

import uuid

import psycopg2
import pytest

from db import init_db as idb
from db.connection import connection_params


def answers(*replies):
    it = iter(replies)
    return lambda _prompt: next(it)


# ---------------------------------------------------------------- prompts
@pytest.mark.unit
def test_confirm_stop_by_default():
    assert idb.confirm_recreate({"lexeme": 5}, "appdb", answers("")) is False


@pytest.mark.unit
def test_confirm_stop_explicit():
    assert idb.confirm_recreate({"lexeme": 5}, "appdb", answers("s")) is False


@pytest.mark.unit
def test_confirm_wrong_db_name_stops():
    assert idb.confirm_recreate({"lexeme": 5}, "appdb", answers("r", "nope")) is False


@pytest.mark.unit
def test_confirm_recreate_with_db_name():
    assert idb.confirm_recreate({"lexeme": 5}, "appdb", answers("r", "appdb")) is True


# ---------------------------------------------------------------- database
db = pytest.mark.db


@pytest.fixture(scope="module")
def throwaway_params():
    admin = connection_params()
    admin_conn = psycopg2.connect(**admin, connect_timeout=3)
    admin_conn.autocommit = True
    name = f"raej_initdb_{uuid.uuid4().hex[:8]}"
    with admin_conn.cursor() as cur:
        cur.execute(f'CREATE DATABASE "{name}"')
    yield {**admin, "dbname": name}
    with admin_conn.cursor() as cur:
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
    admin_conn.close()


@pytest.fixture
def conn(throwaway_params):
    c = psycopg2.connect(**throwaway_params)
    _reset(c)
    yield c
    c.rollback()
    _reset(c)
    c.close()


def _reset(c):
    with c.cursor() as cur:
        cur.execute("DROP VIEW IF EXISTS v_gloss_candidates")
        for t in idb.NEW_TABLES + idb.OLD_TABLES:
            cur.execute(f'DROP TABLE IF EXISTS "{t}" CASCADE')
        cur.execute("DROP SCHEMA IF EXISTS gold CASCADE")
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

    assert idb.init_db(conn, recreate=True, input_fn=answers("s"), interactive=True) == 1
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

    assert idb.init_db(conn, recreate=True, input_fn=answers("r", dbname), interactive=True) == 0
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM lang")
        assert cur.fetchone()[0] == 0
        cur.execute("SELECT count(*) FROM pos")
        assert cur.fetchone()[0] == len(idb.POS_SEED)


@db
def test_recreate_non_interactive_without_yes_stops(conn):
    idb.init_db(conn, assume_yes=True)
    assert idb.init_db(conn, recreate=True, input_fn=_no_prompt, interactive=False) == 1


@db
def test_yes_flag_recreates_without_prompt(conn):
    idb.init_db(conn, assume_yes=True)
    assert idb.init_db(conn, assume_yes=True, input_fn=_no_prompt, interactive=False) == 0


# ---------------------------------------------------------------- default: in place (Gate 1 hybrid)
def _lang_count(c):
    with c.cursor() as cur:
        cur.execute("SELECT count(*) FROM lang")
        return cur.fetchone()[0]


@db
def test_default_rerun_keeps_data_and_never_prompts(conn):
    assert idb.init_db(conn, input_fn=_no_prompt, interactive=False) == 0
    with conn.cursor() as cur:
        cur.execute("INSERT INTO lang (code, name) VALUES ('xx', 'Test')")
    conn.commit()
    assert idb.init_db(conn, input_fn=_no_prompt, interactive=False) == 0
    assert idb.init_db(conn, input_fn=_no_prompt, interactive=True) == 0
    assert _lang_count(conn) == 1


@db
def test_default_applies_gold_schema_and_lexeme_source(conn):
    assert idb.init_db(conn, input_fn=_no_prompt, interactive=False) == 0
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'gold'")
        assert cur.fetchone()[0] >= 4
        cur.execute("""SELECT column_default FROM information_schema.columns
                       WHERE table_name = 'lexeme' AND column_name = 'source'""")
        assert "vulgar" in cur.fetchone()[0]


@db
def test_recreate_also_empties_gold(conn):
    idb.init_db(conn, assume_yes=True)
    with conn.cursor() as cur:
        cur.execute("INSERT INTO lang (code, name) VALUES ('xx', 'Test') RETURNING lang_id")
        lang_id = cur.fetchone()[0]
        cur.execute("INSERT INTO gold.lexicon_stats (lang_id, pos_code, polysemy_bucket, lexemes, senses, avg_senses) "
                    "VALUES (%s, 'n', '1', 1, 1, 1)", (lang_id,))
    conn.commit()
    assert idb.init_db(conn, assume_yes=True, input_fn=_no_prompt, interactive=False) == 0
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM gold.lexicon_stats")
        assert cur.fetchone()[0] == 0


@db
def test_cli_default_and_yes(throwaway_params, monkeypatch, conn):
    for key, env in (("host", "POSTGRES_HOST"), ("port", "POSTGRES_PORT"), ("user", "POSTGRES_USER"),
                     ("password", "POSTGRES_PASSWORD"), ("dbname", "POSTGRES_DB")):
        monkeypatch.setenv(env, str(throwaway_params[key]))
    assert idb.main([]) == 0
    assert idb.main([]) == 0
    assert idb.main(["--yes"]) == 0
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert idb.main(["--recreate"]) == 1


@db
def test_dim_model_accepts_ollama_and_old_databases_upgrade(conn):
    """Gate 2 schema change (approved by Eric): provider CHECK allows 'ollama'; existing databases upgrade in place."""
    assert idb.init_db(conn, input_fn=_no_prompt, interactive=False) == 0
    with conn.cursor() as cur:  # simulate a database created before the change
        cur.execute("ALTER TABLE dim_model DROP CONSTRAINT dim_model_provider_check")
        cur.execute("ALTER TABLE dim_model ADD CONSTRAINT dim_model_provider_check CHECK (provider IN ('lmstudio','openai'))")
    conn.commit()
    assert idb.init_db(conn, input_fn=_no_prompt, interactive=False) == 0
    with conn.cursor() as cur:
        cur.execute("INSERT INTO dim_model (provider, model_name) VALUES ('ollama', 'gpt-oss:20b')")
        cur.execute("SAVEPOINT bad")
        with pytest.raises(psycopg2.errors.CheckViolation):
            cur.execute("INSERT INTO dim_model (provider, model_name) VALUES ('bogus', 'x')")
        cur.execute("ROLLBACK TO SAVEPOINT bad")
    conn.commit()


EVAL_COLUMNS = ("run_id", "context_mode", "item_id", "reference_text", "exact_match", "similarity", "validity", "status")


@db
def test_eval_run_columns_and_old_fact_rows_upgrade(conn):
    """Schema change (approved by Eric, 2026-10-15): dim_run + per-row evaluation columns; old rows get context_mode."""
    assert idb.init_db(conn, input_fn=_no_prompt, interactive=False) == 0
    with conn.cursor() as cur:  # simulate a database created before the change, with one RAG and one no-retrieval row
        cur.execute("ALTER TABLE fact_translation " + ", ".join(f"DROP COLUMN {c}" for c in EVAL_COLUMNS))
        cur.execute("DROP TABLE dim_run")
        cur.execute("INSERT INTO lang (code, name) VALUES ('xx', 'X') RETURNING lang_id")
        lang_id = cur.fetchone()[0]
        cur.execute("INSERT INTO dim_model (provider, model_name) VALUES ('ollama', 'm') RETURNING model_id")
        model_id = cur.fetchone()[0]
        cur.execute("INSERT INTO dim_prompt (version, template_hash) VALUES ('v1', 'h') RETURNING prompt_id")
        prompt_id = cur.fetchone()[0]
        cur.execute("INSERT INTO dim_date VALUES (20261015, '2026-10-15', 2026, 10, 42)")
        for on in (True, False):
            cur.execute("""INSERT INTO fact_translation (date_key, lang_id, model_id, prompt_id, direction, retrieval_enabled, source_text)
                           VALUES (20261015, %s, %s, %s, 'en_to_target', %s, 'x')""", (lang_id, model_id, prompt_id, on))
    conn.commit()
    assert idb.init_db(conn, input_fn=_no_prompt, interactive=False) == 0
    with conn.cursor() as cur:
        cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name = 'fact_translation'")
        assert set(EVAL_COLUMNS) <= {r[0] for r in cur.fetchall()}
        cur.execute("SELECT retrieval_enabled, context_mode FROM fact_translation ORDER BY retrieval_enabled")
        assert cur.fetchall() == [(False, "no_retrieval"), (True, "rag")]
        cur.execute("INSERT INTO dim_run (tag, suite, context_length) VALUES ('t', 'gold', 49152) RETURNING run_id")
        assert cur.fetchone()[0]
        cur.execute("SAVEPOINT bad")
        with pytest.raises(psycopg2.errors.CheckViolation):
            cur.execute("UPDATE fact_translation SET context_mode = 'bogus'")
        cur.execute("ROLLBACK TO SAVEPOINT bad")
    conn.commit()
    assert "dim_run" in idb.ANALYTICS_TABLES


# ---------------------------------------------------------------- Gate 4: external Postgres without pgvector
class _NoVectorCursor:
    """Stands in for a Postgres server that has no pgvector package (only pg_available_extensions is consulted)."""

    def __init__(self, log):
        self.log, self._rows = log, []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, query, params=None):
        self.log.append(query)
        self._rows = [] if "pg_available_extensions" in query else [(0,)]

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return self._rows


class _NoVectorConn:
    def __init__(self):
        self.log, self.rolled_back = [], False

    def cursor(self):
        return _NoVectorCursor(self.log)

    def get_dsn_parameters(self):
        return {"dbname": "external", "host": "db.example"}

    def rollback(self):
        self.rolled_back = True

    def commit(self):
        raise AssertionError("must not commit")

    def close(self):
        pass


@pytest.mark.unit
def test_missing_pgvector_fails_with_a_clear_message():
    conn = _NoVectorConn()
    with pytest.raises(idb.PgVectorMissingError, match="pgvector") as info:
        idb.init_db(conn, input_fn=_no_prompt, interactive=False)
    assert "pgvector/pgvector:pg16" in str(info.value) and "db.example" in str(info.value)
    assert conn.rolled_back
    assert not any("CREATE" in q for q in conn.log)  # checked before any schema statement


@pytest.mark.unit
def test_cli_reports_missing_pgvector_and_exits_2(monkeypatch, capsys):
    monkeypatch.setattr(idb, "_connect_with_retry", lambda: _NoVectorConn())
    assert idb.main([]) == 2
    assert "pgvector" in capsys.readouterr().err
