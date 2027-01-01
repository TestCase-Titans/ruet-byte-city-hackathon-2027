# Byte City, Mission 02: Golden Hour

Guide to the documents in this folder. The folder above it is the root of our monorepo.

**Status (morning of 1 January 2027):** no application code yet. Next step: run [PLAN_PROMPT.md](PLAN_PROMPT.md) to create `plan.md` here, then build from it.

## What is here

| Path | What it is | Standing |
|---|---|---|
| [RUET_HACKATHON.md](RUET_HACKATHON.md) | Problem statement, rules, judging | Official |
| [how-a-run-works.md](how-a-run-works.md) | What happened in 21 recorded Test Runner runs, and every scenario type | Ours, observed through the API |
| `city-reference/` | Official API reference and bank documents, if the planning session saves them. Fetched only through the Test Runner's API | Official |
| [tech_stack_RUET.txt](tech_stack_RUET.txt) | The stack we proposed | Ours, open to change |
| [old-plan.md](old-plan.md), [old-risks.md](old-risks.md), [old-research.md](old-research.md) | First plan, risks and research, written before we had the rulebook | Ours, outdated in places |
| [../scripts/set-city-key.ps1](../scripts/set-city-key.ps1) | Saves and checks `CITY_KEY` on Windows | Tool |

When files disagree: the live API first, then the rulebook and the saved official documents, then our own files.

## Rules we must not break

- Do not open or decode the files inside the Docker image (rulebook, section 14, rule 4). Use only its API and dashboard. No `docker exec`, `cp`, `save` or `export`.
- `CITY_KEY` lives only in `.env` at the repository root, which Git ignores. Never commit, log or print it.
- Nothing in the code may fit only one test problem, person or account.

## Run the city locally

```bash
docker run --rm -p 127.0.0.1:12027:12027 --add-host=host.docker.internal:host-gateway naim145/byte-city-test-runner
```

Dashboard: http://localhost:12027. On another computer, copy `.env.example` to `.env` and fill in `CITY_KEY`.
