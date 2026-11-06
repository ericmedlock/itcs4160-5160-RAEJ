#!/usr/bin/env bash
# load_db.sh - build or update the RAEJ database on an existing Postgres (no Docker).
#
# By default it inspects the database first and only does what is missing:
#   schema       applied if a table, column or constraint upgrade is missing
#                (the schema files are idempotent: nothing is dropped)
#   dictionary   loaded if the Yopowi source files changed since the last load
#   + grammar    or the data isn't there (upserts: existing rows and their
#                embeddings are kept)
#   conventions  loaded if data/conlang/yopowi_conventions.json differs from the DB
#   embeddings   only with --embed; embeds just the senses that have no vector
#                for the configured model yet
#
# Usage (from anywhere; it switches to the repo root itself):
#     db/load_db.sh                 # check, then add/update only what's missing
#     db/load_db.sh --check         # report what it would do; change nothing
#     db/load_db.sh --embed         # also embed new senses (needs EMBED_* and a
#                                   # reachable LM Studio/Ollama embedding model)
#     db/load_db.sh --rebuild       # DROP and re-create every RAEJ table, then load
#     db/load_db.sh --rebuild --yes #   ... without the confirmation prompt
#
# Connection settings come from the environment or the repo root's .env:
#     POSTGRES_HOST  POSTGRES_PORT  POSTGRES_USER  POSTGRES_PASSWORD  POSTGRES_DB
#
# Needs: python3 (3.10+), network access to PyPI, and the pgvector extension
# installed on the Postgres server (e.g. `sudo apt install postgresql-16-pgvector`).
# Creating the extension needs a superuser, or an owner of the database on
# Postgres 13+ where pgvector is marked trusted.

set -euo pipefail

CHECK=0
EMBED=0
REBUILD=0
YES=0
for arg in "$@"; do
  case "$arg" in
    --check)   CHECK=1 ;;
    --embed)   EMBED=1 ;;
    --rebuild) REBUILD=1 ;;
    --yes)     YES=1 ;;
    -h|--help) sed -n '2,29p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $arg (use --check, --embed, --rebuild, --yes, --help)" >&2; exit 2 ;;
  esac
done
[ "$CHECK" = 1 ] && [ "$REBUILD" = 1 ] && { echo "--check and --rebuild can't be combined." >&2; exit 2; }

die() { echo "ERROR: $*" >&2; exit 1; }

# --- 1. Preflight: repo root, python, source files --------------------------
cd "$(dirname "${BASH_SOURCE[0]}")/.."
[ -f db/init_db.py ] && [ -f app/ingestion/run_ingestion.py ] \
  || die "Expected this script in the repo's db/ folder (db/init_db.py not found from $(pwd))."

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
    print(f"  pgvector: {'enabled' if enabled else 'will be enabled by the schema (superuser)'}")
conn.close()
EOF

INGEST_ARGS=(--lang-code yopowi --lang-name Yopowi
             --dictionary "$DATA/YopowiDictionary.csv"
             --vulgar "$DATA/Yopowi.vulgar"
             --supplement "$DATA/YopowiSupplement.csv")

# --- 4. Decide what to do ---------------------------------------------------
if [ "$REBUILD" = 1 ]; then
  if [ "$YES" != 1 ]; then
    echo
    echo "--rebuild DROPS and re-creates all RAEJ tables (lang, lexeme, sense, grammar_rule,"
    echo "sense_embedding, analytics tables ...) in the database above. Other tables are untouched."
    read -r -p "Type yes to continue: " answer
    [ "$answer" = "yes" ] || { echo "Stopped; nothing changed."; exit 1; }
  fi
  SCHEMA=rebuild; LOAD_DATA=1; LOAD_CONV=1
else
  echo "Inspecting what the database already has ..."
  # Human-readable findings go to stderr (shown as they are); the decision is
  # the last stdout line: "<schema> <load_data> <load_conventions>".
  DECISION=$("$PY" - <<'EOF'
import hashlib
import sys
from pathlib import Path

from db.init_db import NEW_TABLES, POS_SEED, connect
from app.ingestion.load_conventions import read_conventions

DATA = Path("data/conlang")
SOURCES = ("YopowiDictionary.csv", "Yopowi.vulgar", "YopowiSupplement.csv")
LANG = "yopowi"


def say(msg=""):
    print(msg, file=sys.stderr)


conn = connect()
with conn, conn.cursor() as cur:
    def one(query, args=()):
        cur.execute(query, args)
        row = cur.fetchone()
        return row[0] if row else None

    def constraint(name):
        return one("SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c "
                   "JOIN pg_namespace n ON n.oid = c.connamespace "
                   "WHERE n.nspname = current_schema() AND c.conname = %s", (name,))

    cur.execute("SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = current_schema() AND table_name = ANY(%s)",
                (list(NEW_TABLES),))
    have = {r[0] for r in cur.fetchall()}
    missing = [t for t in NEW_TABLES if t not in have]

    # --- schema: tables, plus every upgrade the (idempotent) schema files carry
    schema_gaps = []
    if missing:
        schema_gaps.append(f"missing tables: {', '.join(missing)}")
    if "lexeme" in have and not one(
            "SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema() "
            "AND table_name = 'lexeme' AND column_name = 'source'"):
        schema_gaps.append("lexeme.source column missing")
    if "grammar_rule" in have and "'convention'" not in (constraint("grammar_rule_kind_check") or ""):
        schema_gaps.append("grammar_rule.kind doesn't allow 'convention'")
    if "dim_model" in have and "'ollama'" not in (constraint("dim_model_provider_check") or ""):
        schema_gaps.append("dim_model.provider doesn't allow 'ollama'")
    if "dim_prompt" in have and constraint("dim_prompt_version_template_hash_key") is None:
        schema_gaps.append("dim_prompt UNIQUE(version, template_hash) missing")
    if not one("SELECT 1 FROM information_schema.views WHERE table_schema = current_schema() "
               "AND table_name = 'v_gloss_candidates'"):
        schema_gaps.append("view v_gloss_candidates missing")
    if "pos" in have and one("SELECT count(*) FROM pos") < len(POS_SEED):
        schema_gaps.append("pos lookup not fully seeded")

    if len(missing) == len(NEW_TABLES):
        schema = "create"
        say("  schema:      none yet -> create")
    elif schema_gaps:
        schema = "update"
        for gap in schema_gaps:
            say(f"  schema:      {gap} -> update (nothing dropped)")
    else:
        schema = "ok"
        say("  schema:      up to date -> skip")

    # --- dictionary + derivations + grammar: compare source-file hashes
    load_data = True
    if {"lang", "lexeme", "grammar_rule"} <= have:
        meta = one("SELECT source_meta FROM lang WHERE code = %s", (LANG,))
        if meta is None:
            say("  dictionary:  Yopowi not loaded -> load")
        else:
            stored = {Path(p).name: h for p, h in (meta.get("file_sha1") or {}).items()}
            changed = [f for f in SOURCES
                       if stored.get(f) != hashlib.sha1((DATA / f).read_bytes()).hexdigest()]
            lexemes = one("SELECT count(*) FROM lexeme x JOIN lang l USING (lang_id) WHERE l.code = %s", (LANG,))
            rules = one("SELECT count(*) FROM grammar_rule g JOIN lang l USING (lang_id) "
                        "WHERE l.code = %s AND g.kind <> 'convention'", (LANG,))
            if changed:
                say(f"  dictionary:  changed since last load ({', '.join(changed)}) -> load")
            elif not lexemes or not rules:
                say(f"  dictionary:  incomplete ({lexemes} words, {rules} grammar rules) -> load")
            else:
                load_data = False
                say(f"  dictionary:  {lexemes} words, {rules} grammar rules, source files unchanged -> skip")
    else:
        say("  dictionary:  tables not there yet -> load")

    # --- team conventions: compare each entry's hash with the DB row
    _, conventions = read_conventions(DATA / "yopowi_conventions.json")
    wanted = {r.rule_key: (r.source_hash, sorted(r.concept_tags)) for r in conventions}
    load_conv = True
    if "grammar_rule" in have:
        cur.execute("SELECT g.rule_key, g.source_hash, g.concept_tags FROM grammar_rule g "
                    "JOIN lang l USING (lang_id) WHERE l.code = %s AND g.kind = 'convention'", (LANG,))
        stored = {key: (h, sorted(tags)) for key, h, tags in cur.fetchall()}
        stale = sorted(k for k, h in wanted.items() if stored.get(k) != h)
        extra = sorted(set(stored) - set(wanted))
        if stale:
            say(f"  conventions: missing or changed ({', '.join(stale)}) -> load")
        else:
            load_conv = False
            say(f"  conventions: all {len(wanted)} up to date -> skip")
        if extra:
            say(f"  conventions: WARNING in the DB but not in the file (not removed): {', '.join(extra)}")
    else:
        say("  conventions: table not there yet -> load")

    # --- embeddings: report only (embedding needs --embed and a model server)
    if {"sense", "sense_embedding"} <= have:
        senses = one("SELECT count(*) FROM sense")
        cur.execute("SELECT model, count(*) FROM sense_embedding GROUP BY model ORDER BY model")
        by_model = cur.fetchall()
        if by_model:
            for model, n in by_model:
                say(f"  embeddings:  {model}: {n} of {senses} senses")
        else:
            say(f"  embeddings:  none ({senses} senses); run with --embed to create them")
conn.close()

print(schema, int(load_data), int(load_conv))
EOF
  )
  read -r SCHEMA LOAD_DATA LOAD_CONV <<<"$DECISION"
fi

if [ "$CHECK" = 1 ]; then
  echo
  echo "--check: no changes made."
  exit 0
fi

# --- 5. Schema ----------------------------------------------------------------
case "$SCHEMA" in
  rebuild)
    echo "Re-creating the schema (db/init_db.py --yes) ..."
    "$PY" db/init_db.py --yes ;;
  create|update)
    echo "Applying the schema files (idempotent; existing data is kept) ..."
    "$PY" - <<'EOF'
from db.init_db import POS_SEED, SCHEMA_FILES, connect
conn = connect()
with conn, conn.cursor() as cur:  # one transaction: all or nothing
    for f in SCHEMA_FILES:
        print(f"  {f.name}")
        cur.execute(f.read_text(encoding="utf-8"))
    cur.executemany("INSERT INTO pos (pos_code, label, open_class) VALUES (%s, %s, %s) "
                    "ON CONFLICT (pos_code) DO NOTHING", POS_SEED)
conn.close()
EOF
    ;;
  ok) ;;
  *) die "Unexpected inspection result: '$SCHEMA'" ;;
esac

# --- 6. Dictionary + supplement + derivations + grammar ---------------------
if [ "$LOAD_DATA" = 1 ]; then
  echo "Loading dictionary, supplement and grammar ..."
  "$PY" -m app.ingestion.run_ingestion "${INGEST_ARGS[@]}"
fi

# --- 7. Team grammar conventions ----------------------------------------------
if [ "$LOAD_CONV" = 1 ]; then
  echo "Loading team grammar conventions ..."
  "$PY" -m app.ingestion.load_conventions --file "$DATA/yopowi_conventions.json"
fi

# --- 8. Embeddings (incremental: only senses without a vector for this model) -
if [ "$EMBED" = 1 ]; then
  echo "Embedding new or changed senses ..."
  "$PY" -m app.ingestion.run_embeddings --lang-code yopowi
fi

# --- 9. Verify -----------------------------------------------------------------
echo "Verifying ..."
"$PY" - <<'EOF'
import sys
from pathlib import Path
from db.init_db import connect
from app.ingestion.load_conventions import read_conventions

_, conventions = read_conventions(Path("data/conlang/yopowi_conventions.json"))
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
if counts["convention rules"] < len(conventions):
    problems.append(f"convention rules should be at least {len(conventions)}")
if problems:
    sys.exit("FAILED: " + "; ".join(problems))
print("OK: database is up to date.")
EOF
