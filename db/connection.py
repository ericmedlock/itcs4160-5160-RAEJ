import os

import psycopg2
from dotenv import load_dotenv

load_dotenv()


def connection_params(dbname: str | None = None) -> dict:
    return {
        "host": os.environ.get("POSTGRES_HOST", "localhost"),
        "port": int(os.environ.get("POSTGRES_PORT", "5432")),
        "user": os.environ.get("POSTGRES_USER", "admin"),
        "password": os.environ.get("POSTGRES_PASSWORD", "changeme"),
        "dbname": dbname or os.environ.get("POSTGRES_DB", "appdb"),
    }


def connect(dbname: str | None = None, **overrides):
    return psycopg2.connect(**{**connection_params(dbname), **overrides})
