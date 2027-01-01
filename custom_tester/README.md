# Byte City local practice runner

Independent Python 3.9+ simulator. No pip installs, Docker, external services or official key required. All commands below run from `custom_tester` on Windows. Use `python` if `py` is unavailable.

## Start

1. Run `py runner.py` and open [the dashboard](http://127.0.0.1:12028/). Leave this terminal running. If already running, open the link directly.
2. Set the following variables for an isolated copy of your backend and workers. Use a separate database. The backend may consume its own LLM quota.

```powershell
$env:CITY_URL = 'http://127.0.0.1:12028'
$env:CITY_KEY = 'qa-local'
```

3. Start that backend locally on port 9000. The runner calls `http://127.0.0.1:9000/events` by default. Change it in the dashboard if needed. Your backend appends `/v1` to CITY_URL. Both sides send `Authorization: Bearer qa-local`.
4. Click **Check connection**. Expect HTTP 200 on CONNECTION_CHECK within five seconds. Inbound status updates when the backend makes an authenticated API request, for example GET /v1/documents. Click **Start**. The clock starts after the backend posts all four bank tokens back. A run stuck at JOINING is waiting for those callbacks.
5. Use 1 second per city minute for quick checks, 9 for judging speed. Expand events to inspect synthetic payloads. **Send again** repeats the same run_id and n. Stop cancels the run and marks it incomplete. Export the local result after a run. History lives in memory until the runner exits.

**No backend yet?** In a second terminal, run `py preview.py`. Set the dashboard URL to `http://127.0.0.1:9001/events`. Start test-1 at speed 1. The observer completes the handshake and prints event types without making decisions. CHECK is expected. Restore port 9000 before testing the real app. Ctrl+C stops each server.

**Connection troubleshooting.** This runner runs on the host and accepts local HTTP callbacks only. Do not copy the Docker hostname or credentials from a screenshot. A containerized backend must publish its webhook port and be able to reach the host runner. For the simplest setup run both processes directly on Windows. The separate official Docker runner uses port 12027 and its own key. A working backend-to-runner request does not prove the reverse connection. Check the listening port, route, key and network from the runner side. No redirects.

## Coverage

- 16 editable single-transfer checks from `cases.json`. Start with B1, local-D2, F1 and R1. Bank acceptance uses separate policy code. The expected amount, target and outcome drive local review. The legacy fixture fields for basis, cap and channel describe expectations and do not override policy.
- 12 synthetic D1–D12 practice drills and 8 problem sets assembled from public observations. The dashboard and API use `local-D1` and `local-D2` for the original Doel checks. D4 includes a scanned SMS. D6 has two callers, two downstream transfers and a delayed report. D8 merges two paths. D9 has a prior cash-out. D12 changes a Doel rule mid-run.
- All 19 documented API paths, 8 action types, timed cash-outs, watch events, limited records, expiry, renewal, confirmation, release, run-specific rule review, idempotency, inbox recovery, two active runs and a 10-request rolling per-second limit per run. Base documents have a separate limit. See [the supplied contract](http://127.0.0.1:12028/API.md) and [OpenAPI](http://127.0.0.1:12028/openapi.json). The bundled public export supplies 97 bank documents including 21 PDFs.
- The dashboard can inject one 503 or either kind of 504 on the first valid freeze submission. A processed 504 may already be PENDING in LIST_REQUESTS. Check the request history and reuse the idempotency key.
- The API accepts POST /v1/runs with `{"problem":"test-1","team_url":"http://127.0.0.1:9000/events","seconds_per_minute":9}`. The dashboard performs a connection check first. Direct API starts skip the preflight.

## Batch and regression checks

```powershell
py -B -m unittest -v
py qa.py --list
```

The self-tests use temporary loopback ports and a virtual clock plus a timed HTTP freeze. They work while the dashboard runs. For legacy batch mode, stop the dashboard on 12028 first, or choose a different port and match CITY_URL. Run `py qa.py B1 D2 F1 R1 --wait` or `py qa.py --wait` for all 16. Batch mode uses 1 second per minute, defaults to 45 seconds per case, and ends shortly after a decision. Use `--timeout 75` if needed. It writes results-*.json here and exits nonzero on CHECK. D1 and D2 in this CLI retain their original Doel meaning.

## What a result means

PASS covers local assertions only. CHECK includes alternative strategies needing inspection. N2 tests the initial temporary hold only. A temporary hold earns no permanent recovery credit. D12 always needs manual review because a mistaken payment alone does not prove theft. The same applies to the sets containing it. Check the actual explanations, third-party disclosures, persistent timeline, portal permissions, notices and LLM costs by hand. Use `manual-checks.csv` for integration results.

These are original scenarios with approximate timings, evidence, background activity and bank behavior. Caller replies, policy changes, rejection reasons, settlement and scoring are simplified. The runner retries unsuccessful deliveries while active. It cannot reproduce the hidden evaluator, award official marks, or test the deployed UI. Use the official dashboard/API for final test-7 and test-8 rehearsals, restart recovery and concurrent runs. Never include these local fixture answers in the submitted decision engine or put real credentials in this folder.
