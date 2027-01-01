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
