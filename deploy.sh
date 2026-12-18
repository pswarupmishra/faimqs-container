#!/bin/sh
# One-command local/container deployment. Never deletes or recreates data volumes.
set -eu
cd "$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
command -v docker >/dev/null 2>&1 || { echo 'Install Docker Engine/Desktop with Docker Compose v2, then run ./deploy.sh again.' >&2; exit 1; }
docker compose version >/dev/null 2>&1 || { echo 'Install the Docker Compose plugin (docker compose). The legacy docker-compose command is not used.' >&2; exit 1; }
engine_os=$(docker info --format '{{.OSType}}' 2>/dev/null) || { echo 'Cannot reach Docker. Start Docker Desktop with WSL2 integration, or start the Docker service on Linux and check your permissions.' >&2; exit 1; }
[ "$engine_os" = linux ] || { echo 'FAIQM requires a Linux Docker engine. Switch Docker Desktop to Linux containers / WSL2.' >&2; exit 1; }
docker compose up --help | grep -q -- '--wait' || { echo 'Update Docker Compose: this deployment requires up --wait health-check support.' >&2; exit 1; }
# Generate a unique database secret only for a fresh deployment. Existing volumes
# must keep their original role password; changing an env value does not rotate it.
if [ ! -f .env ] && ! docker volume inspect faimqs_postgres_data >/dev/null 2>&1; then
    (umask 077; printf 'POSTGRES_PASSWORD=%s\n' "$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')" > .env)
fi
if [ -f .env ]; then chmod 600 .env; fi
if [ -z "${SUPERSET_DB_PASSWORD:-}" ] && ! grep -q '^SUPERSET_DB_PASSWORD=' .env 2>/dev/null; then
    (umask 077; printf 'SUPERSET_DB_PASSWORD=%s\n' "$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')" >> .env)
fi
docker compose up -d --build --wait --wait-timeout 900
printf '\nFAIQM is ready. Default URL: http://localhost:8080 (see APP_PORT / BIND_ADDRESS overrides).\n'
printf 'Initial admin password: docker compose exec backend cat /run/faimqs/bootstrap-password\n'
printf 'PostgreSQL records and database configuration persist in named Docker volumes.\n'
