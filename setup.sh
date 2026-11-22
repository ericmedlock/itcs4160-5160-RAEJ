#!/usr/bin/env bash
#
# setup.sh — start the RAEJ Sprint 2 demo and check that it works.
#
# The demo: http://localhost:8000/ lets you pick an English word and shows
# its Yopowi translation, looked up live in PostgreSQL. No LLM is involved.
#
# Needs: Docker with the Compose plugin (Docker Desktop on macOS/Windows),
# curl, and free ports 8000 and 5432. Nothing else (no Python, no LLM).
#
# Steps:
#   1. Check that Docker and Compose are installed and running.
#   2. Create .env from .env.example if there isn't one.
#   3. docker compose up -d --build   (postgres + python-app)
#   4. Wait for Postgres. If the RAEJ tables don't exist, load
#      db/raej_demo_seed.sql (schema + Yopowi dictionary). A brand-new
#      volume loads it automatically; this step covers an older, empty one.
#   5. Wait for the app, then check /health, /health/db and one lookup.
#
# Safe to re-run. Stop with:  docker compose down   (add -v to delete the data)
# The previous EC2/venv bootstrap script is kept as setup_sh.bak.

set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

APP_URL="http://localhost:8000"
SEED="db/raej_demo_seed.sql"

step() { printf '\n==> %s\n' "$*"; }
fail() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }

# Run psql inside the postgres container as the configured user/database.
db_psql() {
  docker compose exec -T postgres \
    sh -c 'psql -v ON_ERROR_STOP=1 -q -U "$POSTGRES_USER" -d "$POSTGRES_DB" "$@"' psql "$@"
}

# Retry `curl` until it succeeds or ~60s pass.
wait_for_url() {
  for _ in $(seq 30); do
    curl -fs -o /dev/null "$1" && return 0
    sleep 2
  done
  return 1
}

step "1/5 Checking Docker"
command -v docker >/dev/null || fail "Docker is not installed: https://docs.docker.com/get-docker/"
docker compose version >/dev/null 2>&1 || fail "The Docker Compose plugin is missing ('docker compose version' failed)."
docker info >/dev/null 2>&1 || fail "Docker is installed but not running. Start Docker Desktop and re-run."
command -v curl >/dev/null || fail "curl is required."
echo "OK"

step "2/5 Checking .env"
if [ -f .env ]; then
  echo ".env already exists; leaving it alone."
else
  cp .env.example .env
  echo "Created .env from .env.example (demo password 'changeme'; edit it if you like)."
fi

step "3/5 Starting containers (postgres, python-app)"
docker compose up -d --build

step "4/5 Waiting for Postgres and checking the data"
for _ in $(seq 60); do
  [ "$(docker inspect -f '{{.State.Health.Status}}' postgres 2>/dev/null)" = "healthy" ] && break
  sleep 2
done
[ "$(docker inspect -f '{{.State.Health.Status}}' postgres)" = "healthy" ] \
  || fail "Postgres did not become healthy. See: docker compose logs postgres"

if [ "$(db_psql -tAc "SELECT to_regclass('public.lexeme') IS NOT NULL")" != "t" ]; then
  echo "RAEJ tables not found; loading $SEED ..."
  db_psql < "$SEED"
fi
words=$(db_psql -tAc "SELECT count(*) FROM lexeme")
senses=$(db_psql -tAc "SELECT count(*) FROM sense")
[ "$words" -gt 0 ] || fail "The lexeme table exists but is empty. To start over with a fresh database:
  docker compose down -v && ./setup.sh"
echo "Dictionary loaded: $words Yopowi words, $senses English meanings."

step "5/5 Checking the app"
wait_for_url "$APP_URL/health" || fail "The app did not answer at $APP_URL/health. See: docker compose logs python-app"
echo "GET /health     -> $(curl -fs "$APP_URL/health")"
curl -fs -o /dev/null "$APP_URL/health/db" \
  || fail "/health/db failed: $(curl -s "$APP_URL/health/db")"
echo "GET /health/db  -> OK (backend ran SELECT version() against PostgreSQL)"
curl -fs -X POST -d word=water "$APP_URL/translate" | grep -q "<strong>yald</strong>" \
  || fail "Looking up 'water' did not return 'yald'. See: docker compose logs python-app"
echo "POST /translate -> 'water' = yald"

cat <<EOF

RAEJ demo is running.
  Translator:               $APP_URL/   (needs an LLM and db/load_db.sh: README.md section 4)
  Health check:             $APP_URL/health
  Database check:           $APP_URL/health/db
Stop it with:  docker compose down
EOF
