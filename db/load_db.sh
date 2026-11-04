#!/usr/bin/env bash
# load_db.sh - build the RAEJ database on an existing Postgres (no Docker).
#
# Creates the schema (db/init_db.py) and loads the Yopowi dictionary,
# supplement words, derivations and grammar rules
# (app.ingestion.run_ingestion), then the team grammar conventions
# (app.ingestion.load_conventions). Optionally generates embeddings.
#
# Run from the root of a clone of github.com/ericmedlock/itcs4160-5160-RAEJ:
#     ./load_db.sh            # asks before dropping existing RAEJ tables
#     ./load_db.sh --yes      # no prompt (drops and re-creates RAEJ tables)
#     ./load_db.sh --yes --embed   # also embed every sense (needs EMBED_* + a
#                                  # reachable LM Studio/Ollama embedding model)
#
# Connection settings come from the environment or ./.env:
#     POSTGRES_HOST  POSTGRES_PORT  POSTGRES_USER  POSTGRES_PASSWORD  POSTGRES_DB
#
# Needs: python3 (3.10+), network access to PyPI, and the pgvector extension
# installed on the Postgres server (e.g. `sudo apt install postgresql-16-pgvector`).
# Creating the extension needs a superuser, or an owner of the database on
# Postgres 13+ where pgvector is marked trusted.
#
# WARNING: db/init_db.py --yes DROPS and re-creates every RAEJ table
# (lang, lexeme, sense, grammar_rule, sense_embedding, analytics tables ...).
# Other tables in the database are not touched.

set -euo pipefail

YES=0
EMBED=0
for arg in "$@"; do
  case "$arg" in
    --yes)   YES=1 ;;
    --embed) EMBED=1 ;;
    -h|--help) sed -n '2,24p' "$0"; exit 0 ;;
    *) echo "Unknown option: $arg (use --yes, --embed, --help)" >&2; exit 2 ;;
  esac
done

die() { echo "ERROR: $*" >&2; exit 1; }

# --- 1. Preflight: right folder, python, source files -----------------------
[ -f db/init_db.py ] && [ -f app/ingestion/run_ingestion.py ] \
  || die "Run this from the repo root (db/init_db.py not found)."

DATA=data/conlang
for f in YopowiDictionary.csv Yopowi.vulgar YopowiSupplement.csv yopowi_conventions.json; do
  [ -f "$DATA/$f" ] || die "Missing $DATA/$f (git pull?)."
done

command -v python3 >/dev/null || die "python3 not found."
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
  || die "python3 is $(python3 -V 2>&1); need 3.10 or newer."

# --- 2. Minimal Python environment (only what the DB steps import) ----------
VENV=.venv-db
if [ ! -x "$VENV/bin/python" ]; then
  echo "Creating $VENV ..."
  python3 -m venv "$VENV" || die "python3 -m venv failed (on Ubuntu: sudo apt install python3-venv)."
fi
PY="$VENV/bin/python"
"$PY" -m pip install -q --upgrade pip
"$PY" -m pip install -q psycopg2-binary pydantic python-dotenv
if [ "$EMBED" = 1 ]; then
  "$PY" -m pip install -q requests
fi

# --- 3. Connection and pgvector check ---------------------------------------
echo "Checking the database connection ..."
"$PY" - <<'EOF' || exit 1
import sys
from db.init_db import connect
try:
    conn = connect()
except Exception as exc:
    sys.exit(f"ERROR: cannot connect to Postgres ({exc}). Check POSTGRES_* in .env or the environment.")
with conn, conn.cursor() as cur:
    cur.execute("SELECT current_database(), current_user, version()")
    db, user, version = cur.fetchone()
    print(f"  connected: db={db} user={user}")
    print(f"  {version.split(',')[0]}")
    cur.execute("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'")
    if cur.fetchone() is None:
        sys.exit("ERROR: the pgvector extension is not installed on this Postgres server "
                 "(e.g. sudo apt install postgresql-16-pgvector, then re-run).")
    print("  pgvector: available")
    cur.execute("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
    enabled = cur.fetchone() is not None
    cur.execute("SELECT rolsuper FROM pg_roles WHERE rolname = current_user")
    superuser = cur.fetchone()[0]
    if not enabled and not superuser:
        sys.exit(
            f"ERROR: pgvector is not enabled in database '{db}', and '{user}' is not a superuser,\n"
            "so the schema can't create it. Enable it once as a superuser, then re-run:\n"
            f"    sudo -u postgres psql -d {db} -c 'CREATE EXTENSION IF NOT EXISTS vector;'"
        )
    print(f"  pgvector: {'enabled' if enabled else 'will be enabled by init_db (superuser)'}")
conn.close()
EOF

# --- 4. Schema (drops and re-creates RAEJ tables) ---------------------------
if [ "$YES" != 1 ]; then
  echo
  echo "This DROPS and re-creates all RAEJ tables in the database above."
  read -r -p "Type yes to continue: " answer
  [ "$answer" = "yes" ] || { echo "Stopped; nothing changed."; exit 1; }
fi

echo "Creating the schema (db/init_db.py --yes) ..."
"$PY" db/init_db.py --yes

# --- 5. Dictionary + supplement + derivations + grammar ---------------------
echo "Loading dictionary, supplement and grammar ..."
INGEST_ARGS=(--lang-code yopowi --lang-name Yopowi
             --dictionary "$DATA/YopowiDictionary.csv"
             --vulgar "$DATA/Yopowi.vulgar"
             --supplement "$DATA/YopowiSupplement.csv")
[ "$EMBED" = 1 ] && INGEST_ARGS+=(--embed)
"$PY" -m app.ingestion.run_ingestion "${INGEST_ARGS[@]}"

echo "Loading team grammar conventions ..."
"$PY" -m app.ingestion.load_conventions --file "$DATA/yopowi_conventions.json"

# --- 6. Verify ---------------------------------------------------------------
echo "Verifying ..."
"$PY" - <<'EOF'
import sys
from db.init_db import connect
conn = connect()
with conn, conn.cursor() as cur:
    def one(sql):
        cur.execute(sql)
        return cur.fetchone()[0]
    counts = {
        "pos": one("SELECT count(*) FROM pos"),
        "lexeme (vulgar)": one("SELECT count(*) FROM lexeme WHERE source = 'vulgar'"),
        "lexeme (supplement)": one("SELECT count(*) FROM lexeme WHERE source = 'supplement'"),
        "sense": one("SELECT count(*) FROM sense"),
        "grammar_rule": one("SELECT count(*) FROM grammar_rule"),
        "convention rules": one("SELECT count(*) FROM grammar_rule WHERE kind = 'convention'"),
        "sense_embedding": one("SELECT count(*) FROM sense_embedding"),
    }
conn.close()
for name, n in counts.items():
    print(f"  {name:20} {n}")
problems = []
if counts["pos"] != 12: problems.append("pos should be 12")
if counts["lexeme (vulgar)"] != 3015: problems.append("vulgar lexemes should be 3015")
if counts["grammar_rule"] == 0: problems.append("no grammar rules loaded")
if counts["convention rules"] != 4: problems.append("convention rules should be 4")
if problems:
    sys.exit("FAILED: " + "; ".join(problems))
print("OK: database built.")
EOF
