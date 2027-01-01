# Golden Hour

RUET CSE Fest 2K27 · Byte City AI Hackathon · Mission 02: Golden Hour

An AI service that every bank in Byte City can subscribe to. When a customer reports stolen money, it traces where the money went across the banks, asks the right bank to freeze it under that bank's own rules, and explains every decision. Code decides and acts; the LLM reads and writes.

- Design and build plan: [docs/plan.md](docs/plan.md)
- System design overview: [docs/architecture.md](docs/architecture.md)
- Problem statement: [docs/RUET_HACKATHON.md](docs/RUET_HACKATHON.md)
- How to work in this repository: [CLAUDE.md](CLAUDE.md)

## Layout

| Path | What it is |
|---|---|
| `backend/` | FastAPI event API, case engine and portal API (Python 3.12, PostgreSQL) |
| `frontend/` | Admin panel and bank portal (React, Vite, TypeScript) |
| `deploy/` | Server deployment: Docker Compose, Caddy, scripts |
| `docs/` | Rulebook, plan, design, bank documents (`docs/city-reference/`) |
| `custom_tester/` | A local practice simulator |

## Run locally

1. Copy `.env.example` to `.env` and fill in `CITY_KEY` (or run `scripts/set-city-key.ps1`).
2. Start the Test Runner:
   ```powershell
   docker run --rm -p 127.0.0.1:12027:12027 --add-host=host.docker.internal:host-gateway naim145/byte-city-test-runner
   ```
3. Start the database and the backend:
   ```powershell
   docker compose up -d db
   cd backend
   python -m uv sync
   .venv\Scripts\python -m alembic upgrade head
   .venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
4. Register `http://host.docker.internal:8000/events` in the Test Runner dashboard, or start a run with `POST /v1/runs` and that `team_url`.

## Tests

```powershell
cd backend
.venv\Scripts\python -m pytest -q
```

## Optional tasks and how to check them

| Task | How to check |
|---|---|
| **Linked cases** | Open a case whose stolen money reached an account that another case's money also reached. The case list shows a `linked` badge, and the case page has a **Linked cases** card naming the shared accounts. An officer sees a link only through accounts at their own bank |
| **Money map** | The case page draws the traced accounts bank by bank, with what each holds and what was frozen |
| **Private logs** | `scripts/check-private-logs.sh` on the server searches the backend and proxy logs and the step, LLM-call and doubt tables for phone numbers. `PASS` means none were found |
| **What the LLM sees** | Before any text goes to the LLM, phones, keys, transfer ids (`TX_1`), account ids (`ACC_1`), customer ids (`CUST_1`) and the sender's own name (`PERSON_1`) are masked; the answer gets the real values back (`backend/app/llm/client.py`, `pytest tests/test_llm_masking.py`). Other people's names, such as a relative the sender names, are kept, because a relative's message is linked to the owner's case by name. One gap: images cannot be masked. A PDF whose text holds a transfer id or an amount is read by code and never reaches the LLM; any other PDF (a scan with no text, or text without those) has its first 2 pages sent as images |
| **Officer corrections** | On a theft case, **Officer corrections** → choose an account, say it is or is not a mule, give a reason. The case records a `CORRECTION` step. In a later case, a similar account (same bank, same account type, most signals shared) whose verdict is `UNCLEAR` follows the correction, and its timeline shows "Correction applied". A clear `MULE` or `HONEST` verdict is never overridden: the step says "noted, not applied". A correction never creates a freeze basis or raises an amount |
