#!/usr/bin/env bash
#
# One-time setup for a fresh EC2 instance to run this docker-compose stack.
# Tested against Amazon Linux 2023 and Ubuntu 22.04/24.04.
#
# Usage (as ec2-user / ubuntu, with sudo rights):
#   chmod +x setup-ec2.sh
#   ./setup-ec2.sh
#
# After it finishes, log out and back in (or run `newgrp docker`) so your
# shell picks up docker-group membership without needing sudo, then:
#   cp .env.example .env   # edit passwords
#   docker compose up -d
#   docker compose exec ollama ollama pull llama3.2   # pull a model
 
set -euo pipefail
 
echo ">>> Detecting OS..."
if [ -f /etc/os-release ]; then
  . /etc/os-release
  OS_ID="$ID"
else
  echo "Cannot detect OS (/etc/os-release missing). Aborting."
  exit 1
fi
 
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
 
case "$OS_ID" in
  amzn)
    install_docker_amazon_linux
    ;;
  ubuntu)
    install_docker_ubuntu
    ;;
  *)
    echo "Unsupported OS: $OS_ID. Install Docker + the Compose plugin manually."
    exit 1
    ;;
esac
 
echo ">>> Adding current user to the docker group..."
sudo usermod -aG docker "$USER"
 
echo ">>> Verifying install..."
sudo docker --version
sudo docker compose version
 
cat <<'EOF'
 
Docker and the Compose plugin are installed.
 
Next steps:
  1. Log out and back in (or `newgrp docker`) so you can run docker without sudo.
  2. cp .env.example .env   and edit the passwords.
  3. docker compose up -d
  4. docker compose exec ollama ollama pull llama3.2   (or whatever OLLAMA_MODEL you set)
 
Reminder: only open ports 5432 (Postgres), 27017 (Mongo), and 11434 (Ollama)
in this instance's Security Group if you actually need external access —
otherwise leave them reachable only within the Docker network / EC2 instance.
EOF