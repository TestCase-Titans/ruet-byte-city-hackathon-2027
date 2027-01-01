#!/usr/bin/env bash
# Start a problem on the server's own Test Runner, sending events to the backend container.
# Usage: scripts/start-run.sh test-1 9      (problem, seconds per city minute)
set -euo pipefail
cd "$(dirname "$0")/.."
problem="${1:?problem, for example test-1}"
speed="${2:-9}"
docker compose -f deploy/docker-compose.server.yml --env-file .env exec -T backend \
  python -c "
import json, os, urllib.request
body = json.dumps({'problem': '$problem', 'team_url': 'http://backend:8000/events',
                   'seconds_per_minute': int('$speed')}).encode()
request = urllib.request.Request(os.environ['CITY_URL'] + '/v1/runs', data=body, method='POST',
    headers={'Authorization': 'Bearer ' + os.environ['CITY_KEY'], 'Content-Type': 'application/json'})
print(urllib.request.urlopen(request, timeout=10).read().decode())
"
