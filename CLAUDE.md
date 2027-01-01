# Working in this repository

Read [docs/plan.md](docs/plan.md) first: the READY TO BUILD part, then the section for your task. It is the single source of truth for the design. If the code and the plan disagree, fix the code or change the plan on purpose.

## Rules that are never broken

- Use the Test Runner and the Evaluator only through their API and dashboard. Never open or decode the files inside the Docker image (rulebook §14, rule 4): no `docker exec`, `cp`, `save` or `export` on it.
- Nothing in the code may fit only one test problem, person or account (rule 5). Test problems are test data, never logic.
- `CITY_KEY`, LLM keys and passwords live only in `.env` (ignored by Git) and the server's environment. Never print, log or commit them.
- Code decides and acts; the LLM only reads and writes text (plan §6). No freeze without a recorded transfer, never more than the stolen amount.
- **Commits and pull requests carry no AI name and no `Co-Authored-By` line for an AI.**

## Conventions (plan §14)

- **Python 3.12**, managed with `uv` in `backend/`. `ruff format` and `ruff check` must pass. Type hints on public functions; Pydantic models for payloads.
- **Layout:** modules by responsibility, as in plan §4 (`events/`, `runs/`, `city/`, `jobs/`, `cases/`, `tracing/`, `ledger/`, `policy/`, `llm/`, `guard/`, `portal/`).
- **Naming:** city ids keep the city's names (`city_run_id`, `freeze_id`); our ids end in `_uid`. Money is whole Taka in `int`. City-time fields end in `_city`.
- **Database:** every schema change is a new Alembic migration. Only P1 edits `app/models.py`, `app/contract.py` and migrations.
- **Tests:** `pytest`, named after risk ids from plan §12 (`test_R5_…`). No test may depend on a test problem's ids, names or amounts.
- **Logging:** `structlog` JSON through `app/guard/redact.py`. Log ids and counts, never message text, file text, phones, codes or keys.
- **Audit:** every decision and action is recorded as a step (plan §9 of the rulebook).

## Commands

```powershell
docker compose up -d db                                   # PostgreSQL on 127.0.0.1:55432
cd backend
python -m uv sync                                         # install dependencies
.venv\Scripts\python -m alembic upgrade head              # create or update tables
.venv\Scripts\python -m pytest -q                         # tests (use the golden_test database)
.venv\Scripts\python -m ruff format app tests; .venv\Scripts\python -m ruff check app tests
.venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

The local Test Runner reaches the backend at `http://host.docker.internal:8000/events`.
