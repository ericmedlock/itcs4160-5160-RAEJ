"""
Postgres connection helpers for the web app.

Connection settings come from the POSTGRES_* env vars (see .env.example);
inside docker compose POSTGRES_HOST is the `postgres` service. connect()
loads the repo's .env first, as db/init_db.py does, so `uvicorn app.main:app`
works outside Docker; variables already set in the environment win.
"""

from __future__ import annotations

import os
from typing import Callable

import psycopg2
from dotenv import load_dotenv

VERSION_QUERY = "SELECT version()"


class DatabaseUnavailable(Exception):
    """Postgres could not be reached or the query failed."""


def connect():
    load_dotenv()  # never overrides variables that are already set
    return psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        user=os.getenv("POSTGRES_USER", "admin"),
        password=os.getenv("POSTGRES_PASSWORD", ""),
        dbname=os.getenv("POSTGRES_DB", "appdb"),
        connect_timeout=3,
    )


def postgres_version(connect: Callable = connect) -> str:
    """Run `SELECT version()` and return the server's version string."""
    try:
        conn = connect()
    except psycopg2.Error as exc:
        raise DatabaseUnavailable(str(exc).strip()) from exc
    try:
        with conn.cursor() as cur:
            cur.execute(VERSION_QUERY)
            return cur.fetchone()[0]
    except psycopg2.Error as exc:
        raise DatabaseUnavailable(str(exc).strip()) from exc
    finally:
        conn.close()


def fetch_all(query: str, params: tuple = (), connect: Callable = connect) -> list[tuple]:
    """Run a read-only query and return every row."""
    try:
        conn = connect()
    except psycopg2.Error as exc:
        raise DatabaseUnavailable(str(exc).strip()) from exc
    try:
        with conn.cursor() as cur:
            cur.execute(query, params)
            return cur.fetchall()
    except psycopg2.Error as exc:
        raise DatabaseUnavailable(str(exc).strip()) from exc
    finally:
        conn.close()


def current_postgres_version() -> str:
    """FastAPI dependency wrapper (tests override this)."""
    return postgres_version()
