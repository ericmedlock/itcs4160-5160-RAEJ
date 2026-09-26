#!/usr/bin/env bash
#
# setup.sh — one-shot environment bootstrap for this project.
#
# Steps:
#   1. Check that Docker + the Docker Compose plugin are installed
#      (installs them automatically on Amazon Linux / Ubuntu if missing —
#      useful the first time you run this on a fresh EC2 instance).
#   2. Check that the GitHub CLI (gh) is installed (installs it if missing).
#   3. Bring up the docker-compose stack (postgres, mongodb, ollama,
#      python-app).
#   4. Create a local Python virtual environment (./venv) — this is for
#      running scripts/tools directly on the host against the dockerized
#      services, separate from the containerized python-app.
#   5. Install app/requirements.txt into that venv.
#
# Usage:
#   chmod +x setup.sh
#   ./setup.sh
#
# Safe to re-run: each step is idempotent (skips work that's already done).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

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

check_docker_compose() {
  echo ">>> [1/5] Checking Docker + Docker Compose..."

  if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
    echo "    Docker $(docker --version | cut -d',' -f1) and $(docker compose version --short 2>/dev/null || docker compose version) found."
    return
  fi

  echo "    Docker Compose not found — attempting install..."
  if [ -f /etc/os-release ]; then
    . /etc/os-release
    case "$ID" in
      amzn)   install_docker_amazon_linux ;;
      ubuntu) install_docker_ubuntu ;;
      *)
        echo "    Unsupported OS: $ID. Install Docker + the Compose plugin manually, then re-run this script."
        exit 1
        ;;
    esac
  else
    echo "    Cannot detect OS (/etc/os-release missing). Install Docker manually, then re-run this script."
    exit 1
  fi

  # Let the user's current shell use docker without re-login where possible
  sudo usermod -aG docker "$USER" || true

  if ! docker compose version >/dev/null 2>&1; then
    echo "    Docker Compose still not available. You may need to log out/in (or run 'newgrp docker') and re-run this script."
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

check_gh() {
  echo ">>> [2/5] Checking GitHub CLI (gh)..."

  if command -v gh >/dev/null 2>&1; then
    echo "    $(gh --version | head -n1) found."
    return
  fi

  echo "    gh not found — attempting install..."
  if [ -f /etc/os-release ]; then
    . /etc/os-release
    case "$ID" in
      amzn)   install_gh_amazon_linux ;;
      ubuntu) install_gh_ubuntu ;;
      *)
        echo "    Unsupported OS: $ID. Install gh manually from https://github.com/cli/cli#installation, then re-run this script."
        exit 1
        ;;
    esac
  else
    echo "    Cannot detect OS (/etc/os-release missing). Install gh manually, then re-run this script."
    exit 1
  fi

  if ! command -v gh >/dev/null 2>&1; then
    echo "    gh install appears to have failed. Install it manually from https://github.com/cli/cli#installation."
    exit 1
  fi

  echo "    $(gh --version | head -n1) installed."
}

# ---------------------------------------------------------------------------
# Step 3: bring up the docker-compose stack
# ---------------------------------------------------------------------------
run_docker_compose() {
  echo ">>> [3/5] Starting docker compose stack..."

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
  echo ">>> [4/5] Setting up Python virtual environment..."

  if ! command -v python3 >/dev/null 2>&1; then
    echo "    python3 not found. Install it (e.g. 'sudo dnf install -y python3' or 'sudo apt-get install -y python3-venv') and re-run."
    exit 1
  fi

  if [ -d venv ]; then
    echo "    venv already exists at ./venv — skipping creation."
  else
    python3 -m venv venv
    echo "    Created venv at ./venv"
  fi
}

# ---------------------------------------------------------------------------
# Step 5: install requirements into the venv
# ---------------------------------------------------------------------------
install_requirements() {
  echo ">>> [5/5] Installing Python requirements into venv..."

  # shellcheck disable=SC1091
  source venv/bin/activate

  pip install --upgrade pip
  pip install -r app/requirements.txt

  deactivate
  echo "    Requirements installed. Activate with: source venv/bin/activate"
}

check_docker_compose
check_gh
run_docker_compose
setup_venv
install_requirements

cat <<'EOF'

Setup complete.

  - Containers running:      docker compose ps
  - Tail logs:                docker compose logs -f
  - Pull an Ollama model:     docker compose exec ollama ollama pull llama3.2
  - Use the local venv:       source venv/bin/activate
  - Authenticate gh:          gh auth login

Reminder: only open ports 5432 (Postgres), 27017 (Mongo), and 11434 (Ollama)
in this instance's Security Group if you actually need external access.
EOF
