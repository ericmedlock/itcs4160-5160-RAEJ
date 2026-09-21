"""
Database initialization script.

Applies db/postgres_schema.sql against the configured Postgres instance
(see POSTGRES_* env vars in .env.example). Intended to be run once
before app.ingestion.run_ingestion, and safe to re-run (idempotent
CREATE TABLE IF NOT EXISTS statements).
"""

def init_db() -> None:
    """Apply the Postgres schema to the configured database."""
    raise NotImplementedError


if __name__ == "__main__":
    init_db()
