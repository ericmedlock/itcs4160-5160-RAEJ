#!/usr/bin/env bash
#
# setup.sh — one-shot environment bootstrap for this project.
#
# Steps:
#   1. Check that Docker + the Docker Compose plugin are installed
#      (installs them automatically if missing):
#        - Amazon Linux / Ubuntu (e.g. a fresh EC2 instance): native package
#          install of the Docker Engine + Compose plugin.
#        - macOS (Intel or Apple Silicon): Docker Desktop via Homebrew cask.
#        - Windows (Git Bash / MSYS, or WSL): Docker Desktop via winget when
#          run from native Windows, or the Ubuntu path when run inside WSL.
#   2. Check that the GitHub CLI (gh) is installed (installs it if missing),
#      using the matching package manager for each OS above.
#   3. Bring up the docker-compose stack (postgres,
#      python-app).
#   4. Create a local Python virtual environment (./venv) — this is for
#      running scripts/tools directly on the host against the dockerized
#      services, separate from the containerized python-app.
#   5. Install requirements.txt into that venv.
#   6. Wait until the Postgres container reports healthy, then run
#      db/init_db.py from the venv to create the schema. If RAEJ tables
#      already exist it asks before dropping anything (answer "stop" to keep
#      the database unchanged).
#
# Usage:
#   chmod +x setup.sh
#   ./setup.sh
#
# On native Windows, run this from Git Bash (not PowerShell/cmd). WSL is
# recommended instead for the smoothest experience, since it hits the Linux
# install path directly.
#
# Safe to re-run: each step is idempotent (skips work that's already done).
#
# Docker Desktop provides everything the stack needs (Postgres, Java, Spark,
# Python all run in containers). Java 21 is only needed on the host if you
# want to run the PySpark Gold job outside Docker. LM Studio runs on the host.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# ---------------------------------------------------------------------------
# Step 0: detect the host OS
# ---------------------------------------------------------------------------
# Sets OS_KIND to one of: amzn, ubuntu, macos, windows, other
detect_os() {
  case "$(uname -s)" in
    Darwin)
      OS_KIND="macos"
      ;;
    MINGW*|MSYS*|CYGWIN*)
      OS_KIND="windows"
      ;;
    Linux)
      if [ -f /etc/os-release ]; then
        . /etc/os-release
        case "$ID" in
          amzn)   OS_KIND="amzn" ;;
          ubuntu) OS_KIND="ubuntu" ;;
          *)      OS_KIND="other" ;;
        esac
      else
        OS_KIND="other"
      fi
      ;;
    *)
      OS_KIND="other"
      ;;
  esac
}

detect_os

# ---------------------------------------------------------------------------
# Step 1: check Docker + Docker Compose are installed (install if missing)
# ---------------------------------------------------------------------------
install_docker_amazon_linux() {
  echo ">>> Installing Docker on Amazon Linux..."
  sudo dnf update -y
  sudo dnf install -y docker
  sudo systemctl enable --now docker

  echo ">>> Installing Docker Compose plugin..."
  DOCKER_CONFIG=${DOCKER_CONFIG:-/usr/local/lib/docker}
  sudo mkdir -p "$DOCKER_CONFIG/cli-plugins"
  COMPOSE_VERSION="v2.29.7"
  sudo curl -SL "https://github.com/docker/compose/releases/download/${COMPOSE_VERSION}/docker-compose-linux-$(uname -m)" \
    -o "$DOCKER_CONFIG/cli-plugins/docker-compose"
  sudo chmod +x "$DOCKER_CONFIG/cli-plugins/docker-compose"
}

install_docker_ubuntu() {
  echo ">>> Installing Docker on Ubuntu..."
  sudo apt-get update -y
  sudo apt-get install -y ca-certificates curl gnupg
  sudo install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  sudo chmod a+r /etc/apt/keyrings/docker.gpg
  echo \
    "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
    $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
    sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
  sudo apt-get update -y
  sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
  sudo systemctl enable --now docker
}

install_docker_macos() {
  echo ">>> Installing Docker Desktop on macOS ($(uname -m))..."

  if ! command -v brew >/dev/null 2>&1; then
    echo "    Homebrew not found — installing it first..."
    NONINTERACTIVE=1 /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    if [ "$(uname -m)" = "arm64" ]; then
      eval "$(/opt/homebrew/bin/brew shellenv)"
    else
      eval "$(/usr/local/bin/brew shellenv)"
    fi
  fi

  brew install --cask docker

  echo "    Launching Docker Desktop (first launch may prompt for permissions)..."
  open -a Docker || true

  echo "    Waiting for the Docker daemon to come up..."
  for _ in $(seq 1 60); do
    if docker system info >/dev/null 2>&1; then
      return
    fi
    sleep 2
  done

  echo "    Docker Desktop did not report ready after two minutes. Open the Docker app"
  echo "    manually, wait for it to say \"Docker Desktop is running\", then re-run this script."
}

install_docker_windows() {
  echo ">>> Installing Docker Desktop on Windows..."

  if command -v winget >/dev/null 2>&1; then
    winget install -e --id Docker.DockerDesktop --accept-source-agreements --accept-package-agreements
    echo "    Docker Desktop installed. It needs a manual first launch (and possibly a reboot"
    echo "    to enable WSL2/virtualization) before 'docker' works from this shell. Launch it"
    echo "    from the Start menu, wait for it to say \"Docker Desktop is running\", then re-run"
    echo "    this script."
  else
    echo "    winget not found. Install Docker Desktop manually from:"
    echo "      https://www.docker.com/products/docker-desktop/"
    echo "    then re-run this script from Git Bash."
  fi
  exit 1
}

check_docker_compose() {
  echo ">>> [1/6] Checking Docker + Docker Compose..."

  if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
    echo "    Docker $(docker --version | cut -d',' -f1) and $(docker compose version --short 2>/dev/null || docker compose version) found."
    return
  fi

  echo "    Docker Compose not found — attempting install..."
  case "$OS_KIND" in
    amzn)    install_docker_amazon_linux ;;
    ubuntu)  install_docker_ubuntu ;;
    macos)   install_docker_macos ;;
    windows) install_docker_windows ;;
    *)
      echo "    Unsupported/undetected OS. Install Docker + the Compose plugin manually, then re-run this script."
      exit 1
      ;;
  esac

  # Let the user's current shell use docker without re-login where possible
  # (only meaningful on Linux; harmless no-op elsewhere since the group won't exist)
  if [ "$OS_KIND" = "amzn" ] || [ "$OS_KIND" = "ubuntu" ]; then
    sudo usermod -aG docker "$USER" || true
  fi

  if ! docker compose version >/dev/null 2>&1; then
    echo "    Docker Compose still not available. On Linux you may need to log out/in (or run"
    echo "    'newgrp docker'); on macOS/Windows make sure Docker Desktop has fully started."
    echo "    Re-run this script once it is."
    exit 1
  fi

  echo "    Docker Compose installed: $(docker compose version)"
}

# ---------------------------------------------------------------------------
# Step 2: check GitHub CLI (gh) is installed (install if missing)
# ---------------------------------------------------------------------------
install_gh_amazon_linux() {
  echo ">>> Installing GitHub CLI on Amazon Linux..."
  sudo dnf install -y 'dnf-command(config-manager)'
  sudo dnf config-manager --add-repo https://cli.github.com/packages/rpm/gh-cli.repo
  sudo dnf install -y gh --repo gh-cli
}

install_gh_ubuntu() {
  echo ">>> Installing GitHub CLI on Ubuntu..."
  (type -p wget >/dev/null || (sudo apt-get update -y && sudo apt-get install -y wget))
  sudo mkdir -p -m 755 /etc/apt/keyrings
  wget -qO- https://cli.github.com/packages/githubcli-archive-keyring.gpg | \
    sudo tee /etc/apt/keyrings/githubcli-archive-keyring.gpg > /dev/null
  sudo chmod go+r /etc/apt/keyrings/githubcli-archive-keyring.gpg
  sudo mkdir -p -m 755 /etc/apt/sources.list.d
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" | \
    sudo tee /etc/apt/sources.list.d/github-cli.list > /dev/null
  sudo apt-get update -y
  sudo apt-get install -y gh
}

install_gh_macos() {
  echo ">>> Installing GitHub CLI on macOS..."
  if ! command -v brew >/dev/null 2>&1; then
    echo "    Homebrew not found — installing it first..."
    NONINTERACTIVE=1 /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    if [ "$(uname -m)" = "arm64" ]; then
      eval "$(/opt/homebrew/bin/brew shellenv)"
    else
      eval "$(/usr/local/bin/brew shellenv)"
    fi
  fi
  brew install gh
}

install_gh_windows() {
  echo ">>> Installing GitHub CLI on Windows..."
  if command -v winget >/dev/null 2>&1; then
    winget install -e --id GitHub.cli --accept-source-agreements --accept-package-agreements
    echo "    Open a new terminal (Git Bash) so PATH picks up gh, then re-run this script if needed."
  else
    echo "    winget not found. Install gh manually from https://github.com/cli/cli#installation."
  fi
}

check_gh() {
  echo ">>> [2/6] Checking GitHub CLI (gh)..."

  if command -v gh >/dev/null 2>&1; then
    echo "    $(gh --version | head -n1) found."
    return
  fi

  echo "    gh not found — attempting install..."
  case "$OS_KIND" in
    amzn)    install_gh_amazon_linux ;;
    ubuntu)  install_gh_ubuntu ;;
    macos)   install_gh_macos ;;
    windows) install_gh_windows ;;
    *)
      echo "    Unsupported/undetected OS. Install gh manually from https://github.com/cli/cli#installation, then re-run this script."
      exit 1
      ;;
  esac

  if ! command -v gh >/dev/null 2>&1; then
    echo "    gh install appears to have failed, or needs a new shell session to appear on PATH."
    echo "    Install it manually from https://github.com/cli/cli#installation if this persists."
    exit 1
  fi

  echo "    $(gh --version | head -n1) installed."
}

# ---------------------------------------------------------------------------
# Step 3: bring up the docker-compose stack
# ---------------------------------------------------------------------------
run_docker_compose() {
  echo ">>> [3/6] Starting docker compose stack..."

  if [ ! -f .env ] && [ -f .env.example ]; then
    echo "    No .env found — copying .env.example to .env (edit the passwords before production use)."
    cp .env.example .env
  fi

  docker compose up -d --build
  echo "    Stack started. Check status with: docker compose ps"
}

# ---------------------------------------------------------------------------
# Step 4: create a local Python virtual environment
# ---------------------------------------------------------------------------
setup_venv() {
  echo ">>> [4/6] Setting up Python virtual environment..."

  if command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="python3"
  elif command -v python >/dev/null 2>&1; then
    # The official python.org / winget build on Windows installs "python",
    # not "python3".
    PYTHON_BIN="python"
  else
    case "$OS_KIND" in
      amzn)    echo "    python3 not found. Install it with: sudo dnf install -y python3" ;;
      ubuntu)  echo "    python3 not found. Install it with: sudo apt-get install -y python3-venv" ;;
      macos)   echo "    python3 not found. Install it with: brew install python" ;;
      windows) echo "    python not found. Install it with: winget install -e --id Python.Python.3.12" ;;
      *)       echo "    python3 not found. Install Python 3 and re-run." ;;
    esac
    exit 1
  fi

  if [ -d venv ]; then
    echo "    venv already exists at ./venv — skipping creation."
  else
    "$PYTHON_BIN" -m venv venv
    echo "    Created venv at ./venv"
  fi

  # Native Windows venvs put the activate script under Scripts/, not bin/.
  if [ -f venv/bin/activate ]; then
    VENV_ACTIVATE="venv/bin/activate"
  else
    VENV_ACTIVATE="venv/Scripts/activate"
  fi
}

# ---------------------------------------------------------------------------
# Step 5: install requirements into the venv
# ---------------------------------------------------------------------------
install_requirements() {
  echo ">>> [5/6] Installing Python requirements into venv..."

  # shellcheck disable=SC1091
  source "$VENV_ACTIVATE"

  pip install --upgrade pip
  pip install -r requirements.txt

  deactivate
  echo "    Requirements installed. Activate with: source $VENV_ACTIVATE"
}

# ---------------------------------------------------------------------------
# Step 6: wait for Postgres, then create the database schema
# ---------------------------------------------------------------------------
wait_for_postgres() {
  echo ">>> [6/6] Waiting for Postgres to report healthy..."

  for _ in $(seq 1 60); do
    status="$(docker inspect -f '{{.State.Health.Status}}' postgres 2>/dev/null || echo missing)"
    # Healthcheck says healthy AND a live pg_isready from inside the container.
    if [ "$status" = "healthy" ] && \
       docker compose exec -T postgres sh -c 'pg_isready -q -U "$POSTGRES_USER" -d "$POSTGRES_DB"' >/dev/null 2>&1; then
      echo "    Postgres is up."
      return
    fi
    sleep 2
  done

  echo "    Postgres did not become healthy within two minutes (last status: $status)."
  echo "    Check it with: docker compose logs postgres"
  exit 1
}

run_init_db() {
  echo "    Creating the database schema (db/init_db.py)..."

  # shellcheck disable=SC1091
  source "$VENV_ACTIVATE"
  # init_db.py exits 1 when the user chooses to stop; don't let set -e abort.
  set +e
  python db/init_db.py
  rc=$?
  set -e
  deactivate

  case "$rc" in
    0) echo "    Database schema ready." ;;
    1) echo "    Schema step skipped: existing tables left unchanged." ;;
    *) echo "    db/init_db.py failed (exit $rc). No database changes were made."
       echo "    Fix the error above, then run: python db/init_db.py"
       exit 1 ;;
  esac
}

check_docker_compose
check_gh
run_docker_compose
setup_venv
install_requirements
wait_for_postgres
run_init_db

cat <<EOF

Setup complete.

  - Containers running:      docker compose ps
  - Tail logs:                docker compose logs -f
  - Use the local venv:       source $VENV_ACTIVATE
  - Authenticate gh:          gh auth login
  - Re-create the DB schema:  python db/init_db.py   (asks before dropping tables)

Reminder: only open port 5432 (Postgres)
in this instance's Security Group if you actually need external access.
EOF
