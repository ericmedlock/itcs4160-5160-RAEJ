Prompt: create a docker yaml file that installs Postgresql ollama python and mongodb in an ec2 instance

Reply: I built out a full stack rather than just a bare YAML, since "python" isn't a runnable service on its own — it needs a container built from a Dockerfile.


docker-compose.yml — defines postgres (16-alpine), mongodb (7), ollama, and a custom python-app service, all on a shared bridge network with named volumes for persistence and healthchecks so python-app waits until the databases and Ollama are actually ready.


app/Dockerfile, requirements.txt, main.py — a minimal Python container that connects to Postgres, MongoDB, and Ollama's API on startup, as a working example to build your logic on top of.


.env.example — credentials template (copy to .env and change the passwords before running).


setup-ec2.sh — one-time host setup: installs Docker + the Compose plugin on Amazon Linux 2023 or Ubuntu, adds your user to the docker group, and prints the next steps.
