#!/bin/sh
# One-command local/container deployment. Never deletes or recreates data volumes.
set -eu
cd "$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
command -v docker >/dev/null 2>&1 || { echo 'Install Docker Engine/Desktop with Docker Compose v2, then run ./deploy.sh again.' >&2; exit 1; }
docker compose version >/dev/null
# Generate a unique database secret only for a fresh deployment. Existing volumes
# must keep their original role password; changing an env value does not rotate it.
if [ ! -f .env ] && ! docker volume inspect faimqs_postgres_data >/dev/null 2>&1; then
    (umask 077; printf 'POSTGRES_PASSWORD=%s\n' "$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')" > .env)
fi
docker compose up -d --build --wait
printf '\nFAIQM is ready. Default URL: http://localhost:8080 (see APP_PORT / BIND_ADDRESS overrides).\n'
printf 'Initial admin password: docker compose exec backend cat /run/faimqs/bootstrap-password\n'
printf 'PostgreSQL records and database configuration persist in named Docker volumes.\n'
