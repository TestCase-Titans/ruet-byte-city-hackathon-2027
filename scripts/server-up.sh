#!/usr/bin/env bash
# Start or update the whole stack on the server. Keeps all data (never uses "down -v").
# Usage, from the repository root on the server:  scripts/server-up.sh
set -euo pipefail
cd "$(dirname "$0")/.."
test -f .env || { echo "Create .env first (see deploy/README.md)"; exit 1; }
df -h . | tail -1
git pull --ff-only
docker compose -f deploy/docker-compose.server.yml --env-file .env up -d --build
docker compose -f deploy/docker-compose.server.yml --env-file .env ps
