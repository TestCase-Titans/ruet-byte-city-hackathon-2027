#!/usr/bin/env bash
# Check that the backend can reach a city server with its key: calls GET /v1/documents.
# Prints only the HTTP status and the document count, never the key.
# Usage: scripts/check-city.sh            (primary source)
#        scripts/check-city.sh evaluator  (EVAL_CITY_URL and EVAL_CITY_KEY)
set -euo pipefail
cd "$(dirname "$0")/.."
which="${1:-primary}"
docker compose -f deploy/docker-compose.server.yml --env-file .env exec -T backend python -c "
import json, os, urllib.request
url, key = (os.environ['EVAL_CITY_URL'], os.environ['EVAL_CITY_KEY']) if '$which' == 'evaluator' \
    else (os.environ['CITY_URL'], os.environ['CITY_KEY'])
request = urllib.request.Request(url.rstrip('/') + '/v1/documents?limit=1',
                                 headers={'Authorization': 'Bearer ' + key})
with urllib.request.urlopen(request, timeout=10) as response:
    print('HTTP', response.status, '- documents:', json.load(response)['total'])
"
