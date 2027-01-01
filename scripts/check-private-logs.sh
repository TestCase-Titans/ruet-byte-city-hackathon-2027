#!/usr/bin/env bash
# Optional task "private logs": search every log for a victim's phone number (plan §12, P2).
# Looks through the backend and proxy logs and a database dump for phone-number patterns.
# Prints the number of matches per place; 0 everywhere is a pass.
set -euo pipefail
cd "$(dirname "$0")/.."
compose="docker compose -f deploy/docker-compose.server.yml --env-file .env"
pattern='(\+?88)?01[0-9X]{3}[- ]?[0-9]{6}|০১[০-৯]{9}'
backend=$($compose logs backend 2>&1 | grep -Ec "$pattern" || true)
web=$($compose logs web 2>&1 | grep -Ec "$pattern" || true)
db=$($compose exec -T db pg_dump -U golden -d golden --data-only \
      -t steps -t llm_calls -t doubts 2>/dev/null | grep -Ec "$pattern" || true)
echo "backend logs: $backend   proxy logs: $web   step log, LLM calls, doubts: $db"
[ "$backend" = 0 ] && [ "$web" = 0 ] && [ "$db" = 0 ] && echo PASS || { echo FAIL; exit 1; }
