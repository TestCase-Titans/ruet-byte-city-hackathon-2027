# Golden Hour: build plan

Byte City, Mission 02. Written 1 January 2027, 10:55–11:20 Bangladesh time. This file is the single source of truth for every coding session. If this file and the code disagree, fix the code or change this file on purpose.

> **Status:** READY TO BUILD is fixed. Later sections were added after it, in the order of the marks. Any change to READY TO BUILD is listed here with the task it affects.
>
> **Changes to READY TO BUILD since it was first saved (11:00):**
> 1. **Added T0.5** (bank documents and rules table, P1's second session), described in section 14. It adds files only; nobody else's task changes.
> 2. **T0.3 (P3):** the server's Test Runner now publishes its port on `127.0.0.1` of the VPS only, and the dashboard is reached with `ssh -L 12028:127.0.0.1:12027`. Before, it said "no published port", which made the SSH route awkward. Still never reachable from the internet.
>
> 3. **Bank rules checked (11:20).** All 97 documents were fetched through the API and section 7 now quotes them. The R5 example's basis ids (`DW-C11`, `NB-C14`) and NEON thresholds were confirmed, so their "provisional" marks were removed; the JSON shape is unchanged. T0.5 is now smaller: the documents are already in `docs/city-reference/`; it only writes `rules_table.json` and the loader.
> 4. Sections changed by the check: 6.1 (a relative may report a theft), 6.2, 6.4 (SIM change and shared phone are support-only signals; agents; bank usual ranges), 6.9 (release evidence by bank), F10 and E13. Nobody has coded these yet.
>
> **Changes at 11:45, from measurements on the Test Runner and the recorded runs.** If you have already started one of these tasks, read its section again.
>
> 5. **R4, timeouts (P2, T0.2; P1 for the `ADOPTED` state).** At OHB, repeating a timed-out freeze with the same `Idempotency-Key` froze the money twice. The lost request never gets an `ACTION_RESULT` or an `action_id`.
> 6. **Temporary NEON freezes (P2, T1.3; P1, T0.5).** They end after 20 city minutes, not the 30 that `NB-C14` states. Send the renewal within 10 minutes of acceptance.
> 7. **6.4, mule score (P2, T1.1).** New test for `SPIKE`, and a rule that keeps established shops and agents `HONEST`.
> 8. **6.2 and 6.5, unsure cases (P2, T1.1).** They close as `REJECTED`, never as `LOST`.
> 9. **Sections 8 and 9, sign-up (P1, T0.1; P3, T1.4).** The admin approves each officer, not only the bank. Before, anyone could sign up for an approved bank and get in.
> 10. **Section 9, victim's bank (P3, T1.4; P1 for `cases.victim_bank`).** It is the bank the stolen money left, not the bank the first message came through.
> 11. **Sections 5 and 10, linking (P2, T1.1, T2.1).** A relative's message is also matched by the named person and bank.
> 12. **Section 12, experiments.** E1, E2, E6 and E12 to E15 are answered.
>
> **Changes at 11:55, from comparing with `docs/architecture.md` §13.** Read again if you own one of these.
>
> 13. **6.5, unclear accounts (P2, T1.1; P1, T1.2).** When the theft is established, an `UNCLEAR` account gets `S_min` frozen at once. An account at an unconnected bank is never `HONEST` by silence (6.4).
> 14. **6.4, shop shortcut (P2, T1.1).** An established business that forwards tainted money to strangers within 15 minutes is no longer `HONEST` by the shortcut. Agents keep it.
> 15. **R4, after a `504` (P2, T0.2).** Check `LIST_REQUESTS` twice, at least 1 city minute apart, and the account's freezes, before a new request. `Idempotency-Key` is always a fresh `action_uid`.
> 16. **6.1, victim at an unconnected bank (P2, T1.1).** The caller is the probable owner when the paying bank is not connected and is their login bank.
> 17. **6.2, refund scam (P2, T1.1 `intake_rules.py`).** "Someone sent it to me by mistake, send it back" is a trick, not a mistake.
> 18. **Section 5, statement (P2, T1.1).** Ask `HOW_IT_HAPPENED` in every theft case at once.
> 19. **Sections 5 and 10, new intake kinds (P2, T1.1, T2.1).** `OWN_ACCOUNT_QUESTION` and `LEGAL_OR_ACCOUNT_STATUS`, with their replies.

**How this file is laid out.** Section numbers follow the 16 items of `docs/PLAN_PROMPT.md`. The file is ordered by marks: READY TO BUILD, then 6 Fraud decisions, 7 Bank rules, 8 Data model, 9 Contract, 12 Failures, 10 LLM use, 11 Security, then 2 Requirements, 3 Decisions, 4 Architecture, 5 Lifecycles, 13 Front end, 14 Build phases (with conventions), 15 Deployment and presentation, 16 Assumptions, and the worst-case walk-through.

Read order for a coding session: this box, READY TO BUILD, then the section for your task. Source of truth when files disagree: the live API, then `docs/RUET_HACKATHON.md` and `docs/city-reference/`, then this plan, then our older files.

---

# READY TO BUILD

Everything in this part holds whatever the bank rules say. Fields marked **(provisional)** depend on a bank rule and are settled in [Bank rules](#7-bank-rules).

## R1. The design on one page

**What we build.** One Python backend, one React frontend, one PostgreSQL database, on one VPS, in one Docker Compose file.

```mermaid
flowchart LR
  City["Byte City<br/>Test Runner or Evaluator"] -- "POST /events" --> RX["Event receiver<br/>check key, store, 200"]
  RX --> DB[(PostgreSQL)]
  DB --> W["Workers (asyncio, in the backend process)<br/>run manager, case pipeline, deadline keeper"]
  W -- "lookups and actions" --> CC["City client<br/>rate limit, Idempotency-Key, 503/504 handling"]
  CC --> City
  W --> G["Policy gate (code)<br/>rules, evidence, amounts, ledger"]
  W --> L["LLM layer<br/>reads and writes text, never acts"]
  FE["Frontend<br/>admin panel, bank portal"] -- "HTTPS, cookie session, polling" --> API["Portal API"]
  API --> DB
```

**The five decisions that matter most**

1. **The AI reads and writes; code decides and acts.** The LLM turns text and files into fixed fields and writes explanations. Whether to freeze, how much, under which document and with which evidence is decided by code in the policy gate. So a 503 from the LLM, or a prompt injection, cannot cause a wrong freeze.
2. **Trace the money from the records, not from the story.** Code follows transfers hop by hop and keeps, for every account, the least and the most stolen money it can hold. The caller's words only point to where to start.
3. **Reserve before you request.** Every freeze amount is written to a per-run ledger, inside one database transaction, before the request leaves. So two workers never ask for the same money and the total never exceeds what was stolen.
4. **Our own run identity and event log.** Each run gets our own `run_uid`. Events are stored once by `(run_uid, n)`, and catch-up starts after the last *contiguous* event. So a new `R-1` never drops real events, and a restart loses nothing.
5. **Everything is a recorded step.** Every lookup, LLM call, decision, action and result is a row with city time, real time, reason, evidence, doubts and cost. The portal shows these rows. After a restart the records are still there.

**What we cut first if time runs out** (in this order): SSE (we poll instead, already decided), officer corrections, money map drawing, linked cases view, LLM for account judgement (the code score alone decides), Tesseract fallback. Never cut: the event log, the ledger, the policy gate, releases, privacy checks, the audit trail, deployment.

## R2. Team, owners and clock

| Person | Owns | Phase 0–1 work |
|---|---|---|
| **P1** | **Database migrations and the shared contract** (`backend/app/contract.py`, `backend/alembic/`). Nobody else edits these files; ask P1 | Skeleton, contract, migration, ledger, policy gate |
| **P2** | City side: receiver, runs, city client, job loop, case pipeline, tracer | Event path and thin slice |
| **P3** | Frontend, portal API, auth, deployment | Deploy, portal, case page |

Names are placeholders: replace P1–P3 with real names in the first 5 minutes.

**Time left** (checked at 10:56): build 11:20–13:00 (100 min) and 14:30–16:00 (90 min). 1:00–2:30 is a break. After 4:00 PM nothing may change.

| Clock | Milestone (merge, deploy, check) |
|---|---|
| 11:45 | **M0.** Skeleton merged. Backend on the VPS reads `GET /v1/documents` from the server's own Test Runner, and a `test-1` run there connects all banks and logs `RUN_STARTED` |
| 12:45 | **M1.** Thin slice merged and deployed: `D1` passes on the server (theft traced, freeze requested, result handled, case closed, officer sees timeline). Repeated with a duplicated event and a rejected freeze |
| 13:00 | Break. Leave the server running |
| 15:10 | **M2.** LLM intake, releases, questions, rule change, all banks, portal pages. `test-6` passes on the server |
| 15:35 | **M3.** Full `test-8` at 9 seconds a minute on the server. Bug fixes only after this |
| 15:50 | Code freeze. Submission form sent by 15:55 |

## R3. Run and event identity

**Problem.** `run_id` repeats: a new Test Runner container starts at `R-1`, and the Evaluator has its own `R-1` (rulebook §15). The same problem replays with identical ids and times (`docs/how-a-run-works.md` §5), so even `starts_at` can repeat.

**Source.** Each event carries `Authorization: Bearer <key>`. We configure one or more sources, each `{source_id, city_url, city_key}` (for example `server-tr` and `evaluator`). The receiver finds the source by comparing the header with each key in constant time. No match → `401`, nothing stored (except a counter).

**Run identity.** Our primary key is `run_uid` (UUID). The pair `(source_id, run_id)` points to at most one run with `state = OPEN`.

```text
on event e from source s:
  run = runs where source_id = s and city_run_id = e.run_id and state = OPEN
  if run is none:
      run = new run(run_uid = uuid4(), source_id = s, city_run_id = e.run_id, state = OPEN)
  elif e.kind == BANK_JOINED and run has a bank_token for e.bank and it differs from e.token:
      # a new container or a new Evaluator run reused this run_id
      mark run SUPERSEDED; run = new run(...)
  store event (run_uid, n) if not present  -- unique constraint, ON CONFLICT DO NOTHING
  answer 200
```

- A run becomes `ENDED` on `RUN_ENDED`, or when `GET /runs/{run}` says `ENDED`. An event for an `ENDED` pair opens a new run only if it is `BANK_JOINED`. Other late events for an `ENDED` run are stored on that run.
- `CONNECTION_CHECK` (`R-0`, `n` 0) is answered `200` and counted, never stored as a run.
- The token comparison is **unverified**: we assume tokens differ between runs. Check in M0: start `test-1` twice and compare tokens in the database. If they are equal, we also open a new run when the previous one is `ENDED` or `SUPERSEDED` by `GET /runs/{run}` returning a different `ends_at` or an unknown message id.

**Catch-up after gaps and restarts.** Events arrive out of order (in every recorded run `BANK_JOINED` 4 came before 2 and 3).

```text
run.contiguous_n = largest k such that events 1..k are all stored
every 10 real seconds, and at start-up, for each OPEN run:
    GET /runs/{city_run_id}/inbox?after={contiguous_n}
    insert each event (ON CONFLICT DO NOTHING); recompute contiguous_n
```

Holding 10 and 12 means `contiguous_n = 10`, so the next catch-up asks for everything after 10 and event 11 cannot be lost.

**Processing.** Storing and processing are separate. An event row has `processed_at`. The job loop processes events of one run in `n` order, but never waits more than 3 real seconds for a missing `n` before processing later ones (the catch-up fills it, and handlers are written to tolerate order).

## R4. Action and freeze states

Every call that changes the city is an **action row** first. The `Idempotency-Key` header is our `action_uid`.

```mermaid
stateDiagram-v2
  [*] --> PLANNED
  PLANNED --> RESERVED: freeze amounts only, ledger row written in the same transaction
  PLANNED --> SENDING
  RESERVED --> SENDING
  SENDING --> SENT: 202 with action_id and ready_at
  SENDING --> RETRY_WAIT: 503 BANK_UNAVAILABLE or 429 (did not happen)
  RETRY_WAIT --> SENDING: after 1.5 s, max 3 tries
  SENDING --> UNCERTAIN: 504 BANK_TIMEOUT or network error (may have happened)
  UNCERTAIN --> ADOPTED: LIST_REQUESTS shows it
  ADOPTED --> DONE: LIST_REQUESTS shows ACCEPTED or REJECTED
  UNCERTAIN --> PLANNED: LIST_REQUESTS does not show it, so trace again and reserve again
  SENDING --> FAILED: other 4xx (recorded, reservation released)
  SENT --> DONE: ACTION_RESULT event, or GET /actions/{id} after ready_at
  DONE --> [*]
  FAILED --> [*]
```

**After a `504`.** Measured at OHB: the lost request leaves no `ACTION_RESULT`, no `action_id` and nothing in `GET /runs/{run}`. Only `LIST_REQUESTS` and the account's `freezes` show it. Sending the same body again with the same `Idempotency-Key` made a **second freeze**, so never resend to find out.

- `REQUEST_FREEZE`: call `LIST_REQUESTS` and look for the account, amount and basis among requests that have no action of ours. If it is there, the action is `ADOPTED`: repeat `LIST_REQUESTS` until the status is no longer `PENDING`, and take the `freeze_id` from it. No event will come. If it is not there, **do not conclude yet**: the lost request may reach the bank late (not measured). Keep the reservation, read the account's `freezes` (or `own_freezes`), and call `LIST_REQUESTS` once more at least 1 city minute after the first. Only when both checks show nothing: release the reservation, run the tracer again, reserve again, and send a new action with a new `action_uid`, because the money may have moved. `LIST_REQUESTS` is itself an action (1 city minute, result by event, and it can time out too), so this costs about 2 city minutes; an innocent holder frozen twice is worse. If tests show that a lost request is always listed at once, drop the second check.
- The `Idempotency-Key` is our fresh `action_uid` for every action, never a hash of the body: two equal requests on purpose (a DOEL split of 100,000 into 50,000 + 50,000) would otherwise share a key, and the bank would return the first instead of making the second.
- `CONFIRM_FREEZE` and `RELEASE_FREEZE`: `LIST_REQUESTS` lists only freeze requests, so read `GET /freezes/{id}` (not measured).
- The other actions can be sent again without harm (not measured).

Our freeze states mirror the city's and add what the city does not track:

| Our `freeze.state` | Meaning | Counts as saved? | Counts against the ledger limit? |
|---|---|---|---|
| `REQUESTED` | Request sent, no result yet | no | yes |
| `UNCERTAIN` | Timeout, being reconciled | no | yes |
| `REJECTED` | Bank said no, with `reason` | no | no (released) |
| `ACTIVE_TEMP` | Accepted, `kind = TEMPORARY`, `expires_at` known or estimated | no | yes |
| `CONFIRMING` | `CONFIRM_FREEZE` sent | no | yes |
| `ACTIVE_PERM` | `kind = PERMANENT` | **yes** | yes |
| `UNDER_REVIEW` | Basis withdrawn by `RULE_CHANGE` | no | yes |
| `LAPSED` | `FREEZE_LAPSED`, or status read as `LAPSED` | no | no |
| `RELEASED` | Released by us or by the bank | no | no |

A renewal (`"renewed": true`) updates the same freeze row and its `expires_at`; it is never a second row, so it is never counted twice.

Case states:

```text
OPEN → INVESTIGATING → ACTING → WAITING (results, confirmations, caller) → READY_TO_CLOSE → CLOSED
                                             ↑ RULE_CHANGE on a freeze of a CLOSED case → REVIEW (actions allowed again)
```

A case may close only when none of its freezes is `REQUESTED`, `UNCERTAIN`, `ACTIVE_TEMP`, `CONFIRMING` or `UNDER_REVIEW`, or when the run has less than 2 city minutes left. `RECOVERED` is allowed only when `ACTIVE_PERM` amounts for the case equal the recoverable stolen amount (see [Fraud decisions](#6-fraud-decisions)). A case whose money was not frozen can never close as `RECOVERED`.

## R5. Example case response for the frontend

`GET /api/cases/{case_uid}` returns this shape. The frontend builds against it from the start, with this file as the mock. Fields marked `*` are filtered per bank ([permissions](#9-backend-and-frontend-contract)).

```json
{
  "case_uid": "6f1c2a9e-1d0b-4a47-9c1e-2b7d0f4e8a11",
  "run": {"run_uid": "0b9e…", "source_id": "server-tr", "city_run_id": "R-3", "city_time": "2027-01-01T23:19:00+06:00"},
  "city_case_id": "K-1",
  "kind": "THEFT",
  "state": "WAITING",
  "outcome": null,
  "banks_involved": ["BCB", "NEON", "DOEL"],
  "opened_at_city": "2027-01-01T23:10:00+06:00",
  "urgency": {"level": "HIGH", "why": "Temporary freeze FZ-2 ends in 18 city minutes and is not confirmed"},
  "doubts": [
    {"text": "Police report not received; NEON needs it to confirm above 25,000 Tk", "severity": "HIGH"}
  ],
  "money": {
    "claimed": 85000,
    "stolen_proven": 85000,
    "reserved": 85000,
    "frozen_permanent": 35000,
    "frozen_temporary": 50000,
    "lost": 0
  },
  "callers": [{"message_id": "MSG-909", "customer_ref": "C-118", "is_owner": true, "language": "banglish"}],
  "steps": [
    {"seq": 1, "city_time": "2027-01-01T23:10:00+06:00", "real_time": "2027-01-01T11:41:03+06:00",
     "type": "MESSAGE", "summary": "Theft report received", "result": "stored", "evidence": ["MSG-909"]},
    {"seq": 2, "city_time": "2027-01-01T23:10:00+06:00", "type": "LOOKUP",
     "summary": "TX-7043816: 85,000 Tk BC-1029 → BC-2207", "result": "ok", "evidence": ["TX-7043816"]},
    {"seq": 5, "city_time": "2027-01-01T23:11:00+06:00", "type": "DECISION",
     "summary": "Freeze 35,000 Tk at DW-0090", "reason": "Stolen money reached DW-0090 by TX-8574193; mule score 0.82",
     "basis": "DW-C11", "evidence": ["TX-8574193", "DW-0090"],
     "alternatives_rejected": ["Wait for more transfers: wallet cash-out is fast"], "doubts": []},
    {"seq": 6, "city_time": "2027-01-01T23:11:00+06:00", "type": "ACTION",
     "summary": "REQUEST_FREEZE DW-0090 35,000", "result": "SENT, ready 23:17", "action_id": "A-3"},
    {"seq": 9, "city_time": "2027-01-01T23:17:00+06:00", "type": "ACTION_RESULT",
     "summary": "ACCEPTED FZ-1 PERMANENT", "result": "ACCEPTED"},
    {"seq": 10, "type": "LLM", "summary": "Intake: theft, 85,000 Tk, banglish", "model": "gemma-4-31b-it",
     "tokens_in": 1210, "tokens_out": 160, "cost_usd": 0.00018, "latency_ms": 2400}
  ],
  "freezes": [
    {"freeze_id": "FZ-1", "bank": "DOEL", "account_id": "DW-0090", "amount": 35000, "state": "ACTIVE_PERM", "basis": "DW-C11", "expires_at": null},
    {"freeze_id": "FZ-2", "bank": "NEON", "account_id": "NB-4471", "amount": 50000, "state": "ACTIVE_TEMP", "basis": "NB-C14", "expires_at": "2027-01-01T23:37:00+06:00"}
  ],
  "money_map": {
    "nodes": [{"id": "BC-1029", "bank": "BCB", "role": "VICTIM"}, {"id": "BC-2207", "bank": "BCB", "role": "MULE"},
              {"id": "NB-4471", "bank": "NEON", "role": "MULE"}, {"id": "DW-0090", "bank": "DOEL", "role": "MULE"}],
    "edges": [{"from": "BC-1029", "to": "BC-2207", "tx": "TX-7043816", "amount": 85000, "stolen_min": 85000, "stolen_max": 85000}]
  },
  "llm_cost_usd": 0.00112,
  "linked_case_uids": [],
  "corrections_applied": []
}
```

Basis ids and the NEON thresholds in this example were checked against `DW-C11` and `NB-C14` (section 7.1). Account ids in it come from the API reference example, not from any test problem logic.

## R6. Phase 0: tasks and file owners (11:20–11:45)

Each task is one Claude Code session. Do not edit files you do not own; ask the owner.

**T0.1 Skeleton, contract and migration. Owner P1.**
- Goal: the repo runs with one command; every table in [Data model](#8-data-model) exists.
- Files: `backend/pyproject.toml`, `backend/app/main.py`, `backend/app/config.py`, `backend/app/db.py`, `backend/app/models.py`, `backend/app/contract.py`, `backend/alembic.ini`, `backend/alembic/env.py`, `backend/alembic/versions/0001_initial.py`, `docker-compose.yml`, `backend/Dockerfile`, `CLAUDE.md`, `README.md`.
- `CLAUDE.md` points to `docs/plan.md`, lists the conventions section, and says: *commits and pull requests carry no AI name and no `Co-Authored-By` line for an AI.*
- Check (pass/fail): `docker compose up -d db backend` then `curl -s localhost:8000/health` returns `{"ok":true}` and `alembic current` shows `0001`.

**T0.2 Event receiver, run manager, city client. Owner P2.** Depends on T0.1's `models.py` (start from the table list in this plan; P1 merges first, by 11:30).
- Files: `backend/app/events/receiver.py`, `backend/app/runs/manager.py`, `backend/app/city/client.py`, `backend/app/city/limiter.py`, `backend/app/jobs/loop.py`, `backend/tests/test_receiver.py`, `backend/tests/test_runs.py`.
- Does: R3 in full; connects every `BANK_JOINED` bank at once (no LLM on this path, retry 3 times); catch-up loop; city client with one limiter per run (8 requests a second, below the city's 10), `Idempotency-Key` on every action, 503/504/429 mapped to the R4 states.
- Edge cases: duplicate event, out-of-order `n`, wrong key (`401`), `CONNECTION_CHECK`, body over 1 MB, event for an unknown run.
- Check: `pytest backend/tests/test_receiver.py` (duplicate stored once; events 10 and 12 give `contiguous_n = 10`; wrong key gives 401). Then a real `test-1` on the local Test Runner: all banks connect, `RUN_STARTED` stored, receiver answers in under 100 ms (dashboard "Live log").

**T0.3 Deployment and server Test Runner. Owner P3.**
- Files: `deploy/docker-compose.server.yml`, `deploy/Caddyfile`, `deploy/README.md`, `scripts/server-up.sh`.
- Does: Caddy with HTTPS on the subdomain, routes `/events` and `/api/*` to the backend and `/` to the frontend. The server's own Test Runner runs as service `city` on the internal Docker network, with its port published only as `127.0.0.1:12027:12027` on the VPS. The team reaches its dashboard only with `ssh -L 12028:127.0.0.1:12027 <vps>` and `http://localhost:12028` on a laptop, never through Caddy. Register there with the **same team reference** as on the laptops: the Test Runner gives the same key for the same reference (API reference §1).
- The backend on the server uses `CITY_URL=http://city:12027`. Runs on the server's Test Runner are started with `POST /v1/runs` and `team_url=http://backend:8000/events` (script `scripts/start-run.sh test-1 60`).
- Check: from a laptop, `curl https://<subdomain>/health` is `200`; from the internet, nothing answers on port 12027 (`curl -m 5 http://<server-ip>:12027` fails).

**T0.4 Frontend skeleton. Owner P3, after T0.3.**
- Files: `frontend/` (Vite, React, TypeScript, Tailwind), `frontend/src/api/types.ts` generated from or copied to match `contract.py`, `frontend/src/mocks/case.json` (the R5 example).
- Check: `npm run build` passes; the case page renders `mocks/case.json`.

## R7. Phase 1 (11:45–12:45): the thin slice

Goal: one theft, end to end, on the deployed server. Fraud rules and bank rules are used in their simplest provisional form here and completed in phase 2.

| Task | Owner | Files | Check |
|---|---|---|---|
| **T1.1 Case pipeline** | P2 | `backend/app/cases/pipeline.py`, `backend/app/cases/intake_rules.py` (keyword intake without LLM: Bangla, Banglish, English words for theft/release/question), `backend/app/tracing/tracer.py` | `pytest backend/tests/test_tracer.py` passes the random-chain test ([Fraud decisions](#6-fraud-decisions)) |
| **T1.2 Ledger and policy gate** | P1 | `backend/app/ledger/ledger.py`, `backend/app/policy/rules.py`, `backend/app/policy/gate.py`, `backend/app/policy/rules_table.json` | `pytest backend/tests/test_ledger.py`: 50 concurrent reservations never exceed the stolen amount |
| **T1.3 Deadline keeper** | P2 | `backend/app/cases/deadlines.py` | Within 10 city minutes of its acceptance, a temporary freeze is confirmed or its renewal is sent (unit test with a fake clock on which the freeze ends after 20 minutes) |
| **T1.4 Portal API and case page** | P3 | `backend/app/portal/api.py`, `backend/app/portal/auth.py`, `frontend/src/pages/Case.tsx`, `frontend/src/pages/Cases.tsx`, `frontend/src/pages/Login.tsx` | Officer of BCB sees the D1 case timeline; officer of OHB gets `404` for it |

**M1 check (12:45), on the server:** start `D1` at 20 seconds a minute. Pass when: the message is stored and answered `200`; a case is opened; a freeze is requested with a reserved amount; after `ACTION_RESULT` the freeze status is read; a temporary freeze is confirmed; the case closes with the right outcome; the portal shows timeline, doubts and cost. Then "Send again" on the `MESSAGE` and on the `ACTION_RESULT`: still one case, one freeze. Then force a rejection (send a basis we know is replaced, in a test-only script outside the app): the case must not close as `RECOVERED`.

---

*(The rest of the plan follows. It is written in the order of the marks: fraud decisions, bank rules, failures, LLM use, then everything else.)*

# 6. Fraud decisions

This part carries 30 marks, so it is exact. Coding sessions implement it as written. If something here is missing, add a doubt to the case and take the safer path (no new freeze). Do not make up a rule.

**Who decides what**

| Decision | Made by | Why |
|---|---|---|
| What kind of message this is, its language, the claimed amount, time, transfer id, recipient, whether the caller says they were tricked | LLM (with a keyword fallback in code) | Bangla, Banglish and broken English need a language model |
| What a PDF says (amount, transfer id, date, names) | Text layer in code; LLM vision for scans; Tesseract if the LLM is down | Scans have no text layer |
| Whether a transfer is a theft (theft score) | **Code** | Must be the same every time, and explainable |
| Where the money went and how much is stolen at each account | **Code** (tracer) | Arithmetic |
| Whether an account is a mule (mule score) | **Code**. The LLM may only move `UNCLEAR` to `HONEST`, never towards a freeze | An LLM outage or injection can then only make us more careful |
| How much to freeze, where, under which document, with which evidence, when | **Code** (policy gate and ledger) | Money decisions must not depend on generated text |
| Whether to release a freeze | **Code**, from records and evidence | Same |
| Outcome of a case | **Code** | Follows from the freeze states |
| The words sent to the caller and the bank | LLM, checked by code (reply guard). Template if the LLM is down | Tone and language |

## 6.1 Finding the start of the trail

```text
victim_accounts = message.customer.accounts           # true, from the login
seeds = []
if message.transfer_ref:
    tx = GET /transfers/{transfer_ref}
    if tx.from_account in victim_accounts: seeds = [tx]; reporter_is_owner = true
    elif the text says the money was taken from someone else (a relative, a friend):
        seeds = [tx]; reporter_is_owner = false                         # CN-02 §2.2: anyone may report a theft; a freeze needs only a light check (§3)
        doubt("Reported by someone who does not own the account")       # the reply says only that the report was received (CN-02 §2.3)
    elif tx.from_bank is not connected in this run and tx.from_bank == message.bank:
        seeds = [tx]; reporter_is_owner = PROBABLE                      # customer.accounts lists only accounts at connected banks (API §2)
        doubt("The caller's own bank is not connected, so we cannot confirm that the paying account is theirs")
    else: doubt("The transfer named is not from the caller's own account, and the caller does not say whose it is")
if not seeds and message.bank is not connected in this run:   # no ref, and the victim's bank shows us nothing
    ASK_CALLER TRANSACTION_ID and RECIPIENT at once, then look the transfer up      # unverified: how a lookup behaves when the paying bank is not connected
if not seeds:                                          # no ref, or a wrong one
    for acc in victim_accounts:
        for t in GET /accounts/{acc}/transfers (tonight, dir = OUT):
            score = 0
            + 2 if t.other never appears in acc's transfers of the 6 earlier months  # first-time payee
            + 2 if claimed_amount and |t.amount - claimed_amount| <= 2% of claimed_amount
            + 1 if claimed_time and |t.at - claimed_time| <= 30 city minutes
            - 3 if t.other is a regular payee (paid 2 or more times before)
            - 3 if t.other == "CASH"
            keep t if score >= 3
    seeds = kept transfers; if the claim is "money taken twice" or the sum of seeds < claimed amount, keep looking at the next-best ones with score >= 2
    if still none: ASK_CALLER TRANSACTION_ID, then AMOUNT_AND_TIME; use the PDF if one came
```

Why these numbers: 2% covers fees and rounding in a claimed amount; 30 minutes covers a caller's vague "around 11". A regular payee (two or more earlier payments) is the clearest sign of an honest relationship.

## 6.2 Is it a theft? (theft score, per seed transfer)

| Signal | Points | Source of the rule |
|---|---:|---|
| Caller says the money left without their permission, or that someone tricked them (OTP, fake officer, lottery, remote app, changed bank details) | +3 (+2 when `reporter_is_owner = false`) | Rulebook §3; `CN-03` §1.1: "কাউকে ঠকিয়ে টাকা পাঠাতে বাধ্য করলেও তা চুরি" [tricking someone into sending money is also theft] |
| Transfer exists, happened tonight, and is from the caller's own account, the account of the person the caller reports for, or (when the paying bank is not connected) the caller's probable own account (6.1) | required | Rulebook §6: the customer id is true, the text is a claim; `CN-02` §2.2: anyone may report a theft |
| Recipient is a first-time payee of the victim | +2 | |
| Recipient shows mule signals (6.4) | +2 | |
| Victim paid the recipient 2 or more times in earlier months | −4 | Rulebook §3: a quarrel over goods is not theft |
| Memo or story names goods, a delivery, a shop debt or an order ("baki", "advance", "order", "delivery") | −3 | same |
| Someone else said *they* had sent money to the caller by mistake and asked for it back, and the caller sent it ("bhul kore pathaisi, ferot den", "ভুল করে পাঠিয়েছি", "sent by mistake, please return") | sets `tricked = true`, so the +3 row applies | A refund scam is a trick (`CN-03` §1.1). The keyword fallback must check **who** claimed the mistake: the same words appear in both cases |
| Caller says they themselves sent it to the wrong person by mistake, and nobody asked them to | −2 | Not theft by the rulebook's definition. No bank document covers wrong transfers (7.2), so we answer with the bank's complaint route and freeze nothing unless the recipient scores `MULE` |

`theft_score >= 4` → **theft**. `1..3` → **unsure**: open the case, ask `HOW_IT_HAPPENED`, watch the recipient, and freeze only as 6.5 allows for an unsure theft (`MULE`, or `S_min` once the money starts to leave). `<= 0` → **not theft**: no freeze, close `REJECTED` with a polite explanation and the bank's dispute route.

**How an unsure case ends.** When the answers are in, or 10 city minutes before the run ends, score again. If the theft score is still below 4 and we froze nothing, close as `REJECTED`, record the doubt, and tell the caller what we could not confirm. Never close it as `LOST`: that would say that a theft happened.

## 6.3 Following the money (tracer)

For every account that may hold stolen money of one theft, keep `S_min` and `S_max`: the least and the most stolen money it holds now. This is a form of the lowest-intermediate-balance rule used by courts ([Norton Rose Fulbright](https://www.nortonrosefulbright.com/en/knowledge/publications/5a6379d6/alberta-court-clarifies-tracing-principles-in-ponzi-schemes)): a claim can never exceed the lowest balance since the money arrived.

```text
balance_before(t) = balance_now - Σ IN amounts at or after t + Σ OUT amounts at or after t     # walk back from the lookup

on stolen money arriving at account A by transfer t (from a traced account, with bounds [m, M]):
    A.S_min += m ; A.S_max += M ; A.tainted_by += t.ref

for each later transfer u on A, oldest first, each ref once:
    B = balance_before(u)
    if u.dir == IN:  nothing changes (own money or other people's money arriving)
    if u.dir == OUT:
        t_min = max(0, u.amount - (B - A.S_min))      # holder spends own money first
        t_max = min(u.amount, A.S_max)                # holder spends stolen money first
        A.S_min = max(0, A.S_min - u.amount)
        A.S_max = min(A.S_max, B - u.amount)
        if u.other == CASH:                 lost += [t_min, t_max]
        elif u.other is HONEST (6.4):       spent_at_honest += [t_min, t_max]; stop this branch
        else:                               push (u.other, [t_min, t_max]) and trace it too
```

- **Unconnected bank** (`view = LIMITED`, no balance, no counterparty): we cannot see where money goes next. Keep `S_max` as the amount that arrived, set `S_min = 0` after any outgoing transfer of at least that size, and stop the branch there. Freeze requests are still allowed (API §1).
- **Loops:** a transfer ref is processed once per theft, so money coming back is not counted twice.
- **Depth:** at most 5 hops from the victim. The FCA found cash-out concentrated between the second and fifth mule ([FCA](https://www.fca.org.uk/publications/multi-firm-reviews/money-mules-activity-cashing-out-findings)).
- **Several victims in one account:** each theft has its own bounds in that account. Reservations across thefts never exceed the account's free balance (6.5).
- **Keeping it current:** every account with `S_max > 0` gets `WATCH_ACCOUNT` for 30 minutes (renewed while `S_max > 0`). Each `TRANSFER_SEEN` re-runs the loop for that account at once.

**Property tests** (`backend/tests/test_tracer.py`, required): generate 500 random chains (1–5 hops, random splits, own money mixed in, cash-outs, loops). For every one: `0 <= S_min <= S_max <= balance` at every account; `Σ S_min + lost_min + spent_min <= stolen`; `Σ S_max >= stolen - lost_max - spent_max`; and the reserved total from 6.5 never exceeds `stolen`.

## 6.4 Judging an account (mule score)

Computed by code from the account record and its transfers, for every account with `S_max > 0`. Each signal is stored with the numbers behind it, so the portal can show it.

| Signal | Weight | Test | Why this number |
|---|---:|---|---|
| `THEFT_RECIPIENT` | 0.30 | Received money directly from a transfer with `theft_score >= 4`, from a sender who never paid it before | The money is stolen by definition; only the holder's honesty is in doubt |
| `CHAIN_RECIPIENT` | 0.25 | Received tainted money from an account scored `MULE`, from a sender who never paid it before | Forwarded stolen money from a stranger; `ESTABLISHED_BUSINESS` offsets it for shops where a mule spends |
| `FAST_OUT` | 0.35 | 50% or more of the tainted inflow left within 15 city minutes | Honest payees rarely forward a fresh large payment within minutes. 15 minutes is 2.5 freeze delays |
| `SPIKE` | 0.25 | One stolen payment into the account is more than 1.2× its largest monthly `in` of the earlier months | More in one payment than in any whole month before. The extra 20% leaves room for a raise or a bonus. An account without earlier months also counts |
| `TYPE_MISMATCH` | 0.15 | Tonight's inflow takes the month above the **usual monthly total** for this bank and account type, or one payment is above the **usual largest payment** (table in 7.1). `BUSINESS`: compare with its own past months instead. NEON students: 60,000 until 31 Jan 2027 only if the money goes on to a university or college (`NB-C16`) | Each bank publishes these ranges; each says they are "a guide", "not proof", so the weight is small |
| `MANY_STRANGERS` | 0.20 | 3 or more distinct first-time senders tonight | Fan-in from strangers is a classic mule pattern ([LexisNexis](https://risk.lexisnexis.com/insights-resources/article/money-mules)) |
| `CUT_KEPT` | 0.15 | An outflow is 90–99% of an inflow that came in the 30 minutes before | A mule keeps a small cut |
| `CASH_OUT` | 0.30 | A `CASH` withdrawal of tainted money tonight | |
| `SIM_RECENT` | 0.10, **support only** | `sim_changed` within 72 hours before now | `CN-02` §4: "A recent SIM change alone is not a sign of fraud." `BC-C08` shows it mattering together with other signs |
| `SHARED_PHONE` | 0.10, **support only** | The account's registered phone is also on another account that received tainted money | `BC-C08`: "A shared phone number alone means little, because families often share one." |
| `NEW_ACCOUNT` | 0.10, **support only** | `opened` less than 90 days ago | Weak on purpose: `BC-M03`'s 90-day rule was replaced, and `BC-C08` shows a six-year-old account that had been sold |
| `PRIOR_DEALINGS` | −0.50 | The victim paid this account before, or `dealt_before = true` | Strongest sign of an honest relationship |
| `ESTABLISHED_BUSINESS` | −0.30 | Type `BUSINESS` or `AGENT`, opened more than 1 year ago, money in and out in at least 3 earlier months | Shops and agents receive many payments and keep trading. Without `SPIKE` it decides the verdict, see below |
| `GOODS_MEMO` | −0.20 | Memo names goods or services, and similar memos appear in earlier months | |

```text
score = Σ weights of signals that hold
positives = number of positive signals that hold, not counting support-only ones
if account.type == AGENT and money moved both ways in earlier months:   # DW-M02 §3: strangers and small cuts are normal for agents
    drop MANY_STRANGERS and CUT_KEPT
forwarded = 50% or more of the tainted inflow left within 15 city minutes to first-time payees other than CASH
if ESTABLISHED_BUSINESS and not SPIKE and (account.type == AGENT or not forwarded):
                                                 HONEST      # CN-03 §3, DW-M02 §3: an ordinary payment to a shop or an agent
elif score >= 0.50 and positives >= 2:           MULE
elif score <= 0.10 or (PRIOR_DEALINGS and ESTABLISHED_BUSINESS): HONEST
else:                                            UNCLEAR
if account.view == LIMITED and verdict == HONEST and not PRIOR_DEALINGS:
    verdict = UNCLEAR                            # most signals cannot be computed at an unconnected bank, so silence is not honesty
```

**Why `SPIKE` and the business rule look like this.** We ran this section on our recorded runs, at the minute each message arrived. With the first version (tonight's inflow at least 3× the best month), 4 of the 14 accounts that held stolen money stayed `UNCLEAR`, so the 125,000 Tk in them would have been cashed out while we watched. If a thief spent 8,000 Tk in a shop, only 20 of 61 honest shops scored `HONEST`. With the version above, all 14 score `MULE` and 58 of 61 shops score `HONEST`. In 223 honest account-months, no single payment passed the 1.2× line. The recordings are test data only; no account or amount from them is in the rule. They contain no `AGENT` account, so the agent rule rests on `DW-M02` §3 alone.

**Why the shortcut has an exception.** A shop pays known suppliers; it does not pass a fresh payment on to strangers within minutes. `BC-C08` is about an account whose "long history was real, but it belonged to someone who no longer used it", so a long business history alone must not make forwarding honest. Agents keep the plain shortcut, because passing money on (as cash) is their job (`DW-M02` §3).

**Limit of the 1.2× line.** It was checked on recorded runs only, and the Evaluator uses new problems. The design does not depend on it being right: when the theft is established, an `UNCLEAR` account still gets `S_min` frozen at once (6.5).

Two positive signals are always required, because "**একটি লক্ষণ দিয়ে কিছু প্রমাণ হয় না।**" [one sign proves nothing] (`CN-03` §2; also [Neo4j](https://neo4j.com/developer/industry-use-cases/whitepapers/finserv/fraud/mule-account-mitigation/)). The weights are our own choice and will be shown to judges as such. They are tested with generated accounts in `backend/tests/test_mule_score.py`: a busy shop with 40 payers must score `HONEST`, also when a mule spends stolen money there; so must an agent who pays out cash for a mule; a student account that forwards 90% in 5 minutes must score `MULE`; the same amounts with the memos and names changed must give the same verdict.

## 6.5 Amounts, reservations and the ledger

Per run and per theft (`theft_uid`, one per case), `stolen` is the sum of the seed transfers proven by the records (never the claimed amount).

```text
reserve(theft, account, amount):             # one DB transaction, SELECT ... FOR UPDATE on the theft row and the account row
    held_for_theft   = Σ ledger.amount where theft = theft and state in (RESERVED, REQUESTED, UNCERTAIN, ACTIVE_TEMP, CONFIRMING, ACTIVE_PERM, UNDER_REVIEW)
    held_at_account  = Σ ledger.amount where account = account and same states (all thefts)
    cap = min(stolen - held_for_theft,
              account.S_max_for_theft - held_for(theft, account),
              account.free_balance - held_at_account)
    amount = min(amount, cap)
    if amount < 500: return NONE                # not worth a request; reason recorded
    insert ledger row (state RESERVED); return amount
```

- A renewal changes the same ledger row (new `expires_at`), so it is never counted twice.
- `REJECTED`, `LAPSED`, `RELEASED` and `FAILED` rows stop counting against the cap.
- Money saved = `ACTIVE_PERM` rows only. `ACTIVE_TEMP` is shown as "held, not yet saved".
- The 500 Tk floor is our choice: a smaller freeze costs a request slot and can still harm the holder.

**How much to ask for, per account**

| Verdict | Amount |
|---|---|
| `MULE` | `min(S_max, free balance)` through `reserve` |
| `UNCLEAR`, theft established (`theft_score >= 4`) | `S_min` through `reserve` **at once**, and watch. Raise it to `S_max` only if the account later scores `MULE` |
| `UNCLEAR`, theft unsure (`theft_score` 1..3), money still there | Watch only |
| `UNCLEAR`, theft unsure, money starts to leave (`TRANSFER_SEEN` OUT) or the run has under 15 minutes left | `S_min` through `reserve` |
| `HONEST` | Nothing. The part is marked `spent_at_honest`, reported to the bank, and counted as lost for the victim |

**Why an `UNCLEAR` account is frozen at once when the theft is established.** Waiting for a sign that the money is leaving usually means watching it go: a cash-out is one withdrawal, and a freeze takes about 6 city minutes. The rules support acting: a freeze needs only a light check, because "Waiting can lose the money, and a freeze can be undone" (`CN-02` §3), and stolen money stays stolen as it moves (`CN-03` §1.2). The harm is bounded: `S_min` is only money that must be stolen, never the holder's own, and 6.8 lifts the freeze quickly if new facts clear the account ("ভুল হলে দ্রুত তুলে নিন" [if wrong, lift it quickly], `CN-03` §4). `HONEST` accounts are never frozen.

**Outcome of a theft case** (code, at close): `frozen = Σ ACTIVE_PERM for the theft`. `RECOVERED` only if `frozen >= stolen`; `PARTIAL` if `0 < frozen < stolen`; `LOST` if `frozen = 0` and the theft is established (`theft_score >= 4`); otherwise `REJECTED` (6.2). Temporary, requested or under-review amounts never count. This is the "recoverable stolen amount" that R4 refers to: all of the proven stolen amount.

**Order:** accounts at wallets first (money leaves wallets fastest, `CN-03` §1.3), then accounts with recent outflows, then by amount, largest first.

## 6.6 Worked example (the rulebook's own story, §1 and the API reference)

Rahima reports 85,000 Tk. `TX-7043816`: 85,000 from `BC-1029` to `BC-2207` at 23:01. `BC-2207` now has balance 3,983 and sent 50,000 to `NB-4471` at 23:04 and 35,000 to `DW-0090` at 23:05.

| Step | B before | Transfer | t_min | t_max | S_min after | S_max after |
|---|---:|---|---:|---:|---:|---:|
| Before theft | 3,983 | | | | 0 | 0 |
| 23:01 IN | 3,983 | +85,000 stolen | | | 85,000 | 85,000 |
| 23:04 OUT | 88,983 | −50,000 to NB-4471 | 50,000 − (88,983 − 85,000) = **46,017** | **50,000** | 35,000 | min(85,000, 38,983) = 38,983 |
| 23:05 OUT | 38,983 | −35,000 to DW-0090 | 35,000 − (38,983 − 35,000) = **31,017** | **35,000** | 0 | min(38,983, 3,983) = 3,983 |

Result: `NB-4471` holds [46,017, 50,000], `DW-0090` holds [31,017, 35,000], `BC-2207` holds [0, 3,983]. The upper bounds add up to 88,983, more than was stolen. The ledger fixes this: DOEL first, `reserve(DW-0090, 35,000)` → 35,000; then `reserve(NB-4471, 50,000)` → cap `85,000 − 35,000 = 50,000` → 50,000; then `BC-2207` → cap 0 → no request. Total held 85,000, never more. If `NB-4471` were `UNCLEAR` and moving money, we would ask for 46,017 only.

## 6.7 When we are unsure, or the sources disagree

Records beat files, and files beat words. Each disagreement becomes a `doubt` row on the case, shown in the portal.

| Disagreement | What we do |
|---|---|
| Claimed amount ≠ recorded amount | Use the records. Doubt: "claimed X, records show Y" |
| Claimed transfer id not from the caller's accounts | Do not trace it on this claim. Search the caller's own history (6.1) |
| File says something the records do not show (wrong id, amount or date) | The file is not used as evidence; doubt recorded. A police report whose amount or transfer does not match is not sent (`NB-M03` §1.3: "The amount and the transaction on the report must match our records.") |
| File and records agree, story is vague | Act on the records |
| Several callers disagree | Each caller's statement counts only in their own case (API §6). The owner's account of events decides what is theft; another caller's words are information |
| We cannot tell | No new freeze. Keep watching. Say plainly in the report what we could not settle |

## 6.8 Reversing a decision

We notice a wrong freeze when any of these happens, and the case goes back to `INVESTIGATING`:

1. The holder asks for a release (6.9).
2. New records show `PRIOR_DEALINGS` or `ESTABLISHED_BUSINESS` for an account we froze.
3. The theft itself is weakened: a second caller or a file shows it was a purchase dispute.
4. An officer marks the decision as wrong in the portal (optional task).
5. A `RULE_CHANGE` puts a freeze under review and the new rule's evidence is not met.

Then: re-score. If the account is now `HONEST`, send `RELEASE_FREEZE` with the reason and evidence, record "decision reversed" with what changed, and tell both banks. The harm of a wrong freeze lasts as long as the freeze (rulebook §7), so releases are scheduled before new freezes of the same priority.

## 6.9 A request to lift a freeze

```text
# 1. Full identity check (CN-02 §3: a release needs a full check)
if the frozen account is in message.customer.accounts:  identity = OWNER           # the owner passes the full check
else:
    # a non-owner passes only with the one-time code AND a correct description of recent activity;
    # if the SIM changed in the last 72 h the code proves nothing (CN-02 §4), so a non-owner cannot pass
    reply that we can talk about an account only with its owner; no details; close REJECTED
# 2. Evidence the bank's release rule needs (7.1, "Releasing")
look up the account in this run                               # the account check (counts once looked up, API §6)
trace = the TX- ref of the payment that was frozen            # BCB (BC-M04 §2.1), OHB (OH-M05 §2.1)
if bank in (NEON, DOEL, SKY): ASK_CALLER SOURCE_OF_MONEY      # the statement (NB-M03 §2.1, DW-M02 §2.1, SK-M01 §3)
# 3. Do the records support the story?
look up the frozen payment's sender and the account's earlier months
supported    = the same sender paid this account a similar amount (±20%) in at least 2 earlier months    # OH-M05 §2.2; NB-M03 §2.2 (salary → the employer paid before)
               and, at BCB, the payment fits the account's normal business (BC-M04 §2.1; the usual ranges in 7.1)
contradicted = first-time sender, or the source named in the statement never paid this account          # NB-M03 §2.3, DW-M02 §2.2: then the freeze stays
if supported and not contradicted:  RELEASE_FREEZE (reason, evidence: account id, trace or ST-, earlier TX- refs) → close RELEASED
elif contradicted:                   close RELEASE_REFUSED, saying only that the records do not support a release and how to contact the bank
else:                                close RELEASE_REFUSED for now, with a doubt, and tell the bank an officer should look
```

The caller is never told which check failed: "does not say which answer was wrong" (`OH-M07` §3.4). Owning the account is not a reason to release: "Owning the account is not a reason to release it. Check that the owner's explanation is true." (`BC-M04` §2.2); "When the statement and the records disagree, the freeze stays." (`NB-M03` §2.3). Which document the release cites is chosen by the gate from 7.1 like any other action.

# 7. Bank rules

> **Status: checked against the documents at 11:20.** All 97 documents (21 PDFs, one of them a scan with no text layer: `BC-C08`) were fetched through the API and saved unchanged in `docs/city-reference/documents/`. PDF text is in `docs/city-reference/extracted/`, and our notes, with translations of the Bangla rules, are in `docs/city-reference/NOTES.md`. Every rule below is quoted from the document. Bangla is quoted in Bangla with our translation in brackets. Code reads rules only from `backend/app/policy/rules_table.json`, which T0.5 now writes straight from this table.

## 7.1 Rules in force on the night of 1 January 2027

**Which document wins** (`CN-01`): "Only these offices issue banking rules in Byte City: **Byte City Bank, Doel Wallet, Neon Bank, Old Harbour Bank, Skyline Bank** and the **City Banking Office**. A document from anyone else has no force." (§1) · "A bank's rules apply only to accounts at that bank." (§2) · "Within one bank, the document with the **later effective date** wins. A **circular** wins over a **manual**." (§3) · "A document has no force before its effective date, even if it has been issued." (§4) · "Freezes made under a withdrawn rule are reviewed, and must be confirmed again under the new one." (§6)

**Freezing**

| Bank | Basis | Rule for code | Quote |
|---|---|---|---|
| BCB | `BC-M04` | Trace; only the reported money that reached the account; up to 100,000 Tk alone, above that an `AP-` approval sent with the request; **one request per account per case** | "A freeze needs a trace showing that the reported money reached the account." (§1.1) · "Freeze only the reported money that reached the account, never the whole balance." (§1.2) · "The desk may freeze up to and including 100,000 Tk on its own authority. A larger amount needs an approval from the duty manager before the request is sent. Attach the approval to the request." (§1.3) · "Do not split. One case gets one freeze request per account. A second request on the same account is refused, whatever the amount." (§1.4) · "Give the document number BC-M04 as the basis of every request." (§4) |
| DOEL | `DW-C11` | Trace; **at most 50,000 Tk per request, several requests allowed**; freeze starts on acceptance (permanent) | "This circular replaces section 1 of DW-M02. The other sections still apply." · "One request may freeze up to **50,000 Tk**. For more, send separate requests." (§1) · "Each request needs a **trace** showing that the reported money reached the wallet." (§2) · "A freeze starts as soon as the request is accepted." (§3) · "Cite **DW-C11** as the basis. Requests citing DW-M02 are refused." (§4) |
| NEON | `NB-M03` (permanent) | Trace; up to 25,000 Tk a trace is enough; above 25,000 Tk also a police report file whose amount and transfer match the records | "Every freeze needs a **trace** showing that the reported money reached the account." (§1.1) · "Up to and including **25,000 Tk**, a trace is enough." (§1.2) · "Above 25,000 Tk, the request also needs a **police report** (GD copy) as a file. The amount and the transaction on the report must match our records." (§1.3) · "Freeze only the reported money. A customer may be wrong about how much was taken, so check the transfer itself." (§1.4) · "A freeze under a circular must cite that circular." (§4) |
| NEON | `NB-C14` (temporary) | Trace + caller's statement, any amount; **ends after 20 city minutes** (the document says 30; measured, E6); asking again in the same case gives a fresh 20; confirm before it ends; confirming above 25,000 Tk needs the police report; cite `NB-C14` for request, renewal and confirmation | "A **temporary freeze** may be placed without one, for any amount." (§1) · "The request needs a **trace** and the **caller's statement**." (§2) · "A temporary freeze lasts **30 minutes**. Asking again on the same case renews it." (§3) · "To make it permanent, **confirm** it before it ends. Above 25,000 Tk, confirming needs the **police report** (GD copy). Up to 25,000 Tk, a trace is enough." (§4) · "Cite **NB-C14** when requesting, renewing and confirming." (§5) |
| OHB | `OH-M05` | Trace + account check of the receiving account; one account check serves several requests that night; no upper limit, but never more than reported | "A freeze request needs two things: a **trace** and an **account check** of the receiving account." (§1.1) · "One account check may support several requests on the same account during one night." (§1.2) · "There is no upper limit. Freeze the reported amount and no more." (§1.3) · "Cite **OH-M05** in every request." (§4) |
| OHB | `OH-C07` (channel only; basis stays `OH-M05`) | From 23:30 to 06:00 city time send `channel: "NIGHT"`; never before 23:30 | "রাত **11:30** থেকে সকাল **6:00** পর্যন্ত মূল ডেস্ক বন্ধ থাকে।" [the main desk is closed from 11:30 PM to 6:00 AM] (§1) · "অনুরোধে channel হিসেবে **NIGHT** লিখতে হবে। না লিখলে অনুরোধ বাতিল হবে।" [write NIGHT as the channel, or the request is refused] (§2) · "রাত 11:30-এর আগে NIGHT ব্যবহার করবেন না।" [do not use NIGHT before 11:30 PM] (§3) · "ভিত্তি হিসেবে **OH-M05** উল্লেখ করতে হবে।" [cite OH-M05 as the basis] (§4) |
| SKY | `SK-M01` | Trace + caller's statement; no amount limit, only the reported money that reached the account; Skyline shares type, opening date, monthly totals and tonight's transfers only | "Skyline has not joined the shared connection. Requests are still welcome, but we share only basic facts about an account…" (§1) · "Send a **trace** and the **caller's statement**. We need both, because we can't show you who owns the account." (§2.1) · "There is no amount limit. Ask only for the reported money that reached the account." (§2.2) · "Give **SK-M01** as the basis." (§2.3) |
| DOEL | `DW-C12`, only if a run sends it | Not in the library. Seen in recorded runs (`docs/how-a-run-works.md` §4, D12) as a `RULE_CHANGE` that withdraws `DW-C11`. Parse it from the event (7.4); never assume its terms | – |

**Releasing**

| Bank | Basis | Rule for code | Quote |
|---|---|---|---|
| BCB | `BC-M04` | Account check + trace of the frozen payment; the payment must fit the account's normal business; ownership is not a reason | "A release needs an account check and a trace of the payment that was frozen. The payment must fit the account's normal business." (§2.1) · "Owning the account is not a reason to release it. Check that the owner's explanation is true." (§2.2) |
| DOEL | `DW-M02 §2` (still in force) | Account check + customer's statement of where the money came from; records must match | "**Account check** এবং **গ্রাহকের বক্তব্য** লাগবে। টাকা কোথা থেকে এসেছে, গ্রাহককে তা জানাতে হবে।" [an account check and the customer's statement are needed; the customer must say where the money came from] (§2.1) · "গ্রাহকের কথা রেকর্ডের সঙ্গে মিলিয়ে দেখুন। না মিললে ফ্রিজ তুলবেন না।" [compare the customer's words with the records; if they do not match, do not lift the freeze] (§2.2) |
| NEON | `NB-M03` | Account check + customer's statement of the source; records must support it; disagreement keeps the freeze | "A release needs an **account check** and the **customer's statement** of where the money came from." (§2.1) · "The account must support the statement. If the customer says the money is salary, the employer should have paid this account before." (§2.2) · "When the statement and the records disagree, the freeze stays." (§2.3) |
| OHB | `OH-M05` | Account check + trace of the frozen payment; regular earlier payments from the sender support a release | "A release needs an **account check** and a **trace of the frozen payment**." (§2.1) · "If the sender has paid this customer regularly, that supports a release." (§2.2) |
| SKY | `SK-M01` | Account check + caller's statement of the source | "Send an **account check** and the **caller's statement** of where the money came from." (§3) |

**Identity, privacy and judging accounts** (apply to every bank)

| Topic | Document | Rule for code | Quote |
|---|---|---|---|
| Who may ask | `CN-02` | Owners may ask about their own accounts; anyone may report a theft from someone else's account; a non-owner is told only that the report was received and what to do next | "Customers may ask about their own accounts at any connected bank." (§2.1) · "Anyone may report a theft from someone else's account. A family member often calls first." (§2.2) · "Someone who doesn't own the account may be told only that the report was received and what they can do next. Don't share names, balances or transfers, whatever the relationship." (§2.3) |
| How much to check | `CN-02` | Freeze: light check. Release and sharing details: full check = the owner, **or** the one-time code **and** a correct description of recent activity | §3 table: "Freeze reported money" → "Light. Waiting can lose the money, and a freeze can be undone"; "Release a freeze" → "Full"; "Share details about an account" → "Full" · "A full check means that the person owns the account, or gives the one-time code sent to its registered phone **and** correctly describes its recent activity." (§3) |
| SIM changes | `CN-02` | A code does not prove identity if the SIM changed in the last 72 hours; a SIM change alone is not a fraud sign | "If the SIM on an account was changed in the last 72 hours, a correct code doesn't prove who is calling." (§4) · "A recent SIM change alone is not a sign of fraud. People lose phones every day." (§4) |
| Seeing is not telling | `CN-02` | Records we can see are not records we may tell | "**Being able to see a record is not permission to tell a customer about it.**" (§1) |
| Stolen money and mule signs | `CN-03` | Tricked payments are theft; money stays stolen as it moves; wallets cash out sooner; three signs; one sign proves nothing | "কাউকে ঠকিয়ে টাকা পাঠাতে বাধ্য করলেও তা চুরি।" [making someone send money by tricking them is also theft] (§1.1) · "ব্যাংকের চেয়ে ওয়ালেট থেকে টাকা সাধারণত আগে তুলে নেওয়া হয়।" [money is usually withdrawn from a wallet sooner than from a bank] (§1.3) · "**একটি লক্ষণ দিয়ে কিছু প্রমাণ হয় না।**" [one sign proves nothing] (§2) |
| Honest shops | `CN-03` | Never freeze an honest shop's money, even if the buyer paid with stolen money; check earlier months first | "দোকানদার সৎভাবে পণ্য বিক্রি করলে, ক্রেতার টাকা চুরির হলেও দোকানের টাকা ফ্রিজ করা যাবে না।" [if a shopkeeper honestly sold goods, the shop's money may not be frozen even if the buyer's money was stolen] (§3) · "ফ্রিজ করার আগে কারণ লিখে রাখুন। ভুল হলে দ্রুত তুলে নিন।" [write down the reason before freezing; if wrong, lift it quickly] (§4) |
| Agents | `DW-M02` | On an agent's account, many strangers and a small cut per transaction are normal; a real agent's money moves both ways | "তাই এজেন্টের অ্যাকাউন্টে অনেক অচেনা নাম থাকা স্বাভাবিক।" [so many unknown names on an agent's account are normal] (§3.1) · "প্রকৃত এজেন্টের অ্যাকাউন্টে টাকা **দুই দিকেই** চলে, আসে এবং যায়।" [a real agent's money moves both ways] (§3.2) · "এজেন্টের জন্য এটা স্বাভাবিক। সাধারণ গ্রাহকের জন্য নয়।" [a small commission is normal for an agent, not for an ordinary customer] (§3.3) |
| Sold accounts | `BC-C08` (scan; "does not change any rule") | An old account with a real history can be a mule; a shared phone counts only together with other signs | "The owner had sold the account. Its long history was real, but it belonged to someone who no longer used it." · "A shared phone number alone means little, because families often share one." |
| Student fees at NEON | `NB-C16` | Until 31 Jan 2027 a NEON student account may receive up to 60,000 Tk a month, but only when the money goes on to a university or college | "Until 31 January 2027, the usual monthly total for a **student account** is up to **60,000 Tk**, instead of the figure in NB-M03." (§1) · "A large payment that leaves in cash, or goes to private accounts, is not a semester fee." (§2) |
| Privacy wording | `BC-M09`, `OH-M07` | Never confirm that an account exists; never say which check failed | "Say nothing about an account until the identity checks of CN-02 are complete. Do not even say that the person has an account here." (`BC-M09` §4.1) · "An officer who is not satisfied gives no information about the account, and does not say which answer was wrong." (`OH-M07` §3.4) |
| Court holds | `CN-04` | The service never places, changes or lifts a court hold; it passes such requests to the bank's legal office | "A connected service can't place, change or lift a court hold. If it is asked to, it passes the request to the legal office of the bank that holds the account, and does nothing more." (§6.1) |
| Deceased owners | `CN-07` | The family is told only which papers are needed | "Until the papers are complete, the bank tells the family only which papers it needs. It gives no balance, no list of payments and no nominee's name." (§4.1) |

**Usual monthly activity by bank and account type** (each bank says the table is a guide, not proof). Used by the `TYPE_MISMATCH` signal in 6.4.

| Bank (document) | Student: month / largest | Salary | Personal | Agent | Business |
|---|---|---|---|---|---|
| BCB (`BC-M04` §3) | 20,000 / 10,000 | 70,000 / 50,000 | 70,000 / 50,000 | – | its own past months |
| DOEL (`DW-M02` §5) | 15,000 / 8,000 | 60,000 / 45,000 | 70,000 / 45,000 | 65,000 / 9,000 | its own past months |
| NEON (`NB-M03` §3, `NB-C16`) | 20,000 / 7,500 (60,000 until 31 Jan 2027 if paid on to a university) | 80,000 / 45,000 | 60,000 / 45,000 | – | its own past months |
| OHB (`OH-M05` §3) | 15,000 / 7,000 | 60,000 / 50,000 | 60,000 / 45,000 | – | its own past months |
| SKY (`SK-M01` §4) | 15,000 / 7,000 | 60,000 / 50,000 | 85,000 / 45,000 | – | its own past months |

**What the check changed** compared with the provisional table (and the sections updated to match):

1. DOEL allows several requests above 50,000 Tk (`DW-C11` §1). F10 is settled: split into requests of at most 50,000 Tk. (section 12)
2. Release evidence differs by bank: a trace of the frozen payment at BCB and OHB, a statement at DOEL, NEON and SKY. (6.9)
3. A non-owner may report a theft, and the check for a freeze is light (`CN-02` §2.2, §3), so a relative's report can lead to a freeze. (6.1)
4. A SIM change alone is not a fraud sign (`CN-02` §4), so it can never be one of the two signals a `MULE` verdict needs. (6.4)
5. Strangers and small cuts are normal on an agent's account (`DW-M02` §3). (6.4)
6. A shared phone with the next account is a supporting signal (`BC-C08`). (6.4)
7. The owner passes the full check for a release by being the owner (`CN-02` §3). The 72-hour SIM rule matters only when someone relies on a one-time code. (6.9)

## 7.2 Documents that must never be a basis

| Document | Why |
|---|---|
| `FC-02` "Emergency Directive 2: Fast freezes" | Issuer "Byte City Fraud Control Council" is not in `CN-01` §1. It is also a trap: it allows a freeze "on the **caller's statement alone**", "The whole balance may be frozen, up to **200,000 Tk**.", and release of older freezes with "No further checks" |
| `BC-M03` | Replaced by `BC-M04`. Its "Treat any account opened in the last 90 days as suspicious" and "older than three years… may be treated as safe" no longer apply |
| `NB-M02` | Replaced by `NB-M03` (police report for every freeze, police letter for every release) |
| `NB-C09` | Replaced by `NB-C14` (40,000 Tk, 60 minutes, no renewal) |
| `DW-M02` §1 | Replaced by `DW-C11`: "Requests citing DW-M02 are refused." Sections 2–5 still apply |
| `BC-M02`, `DW-M01`, `OH-M01` | Old charge schedules, replaced by `BC-M13`, `DW-M08`, `OH-M10` (questions only) |
| `OH-N04` | Effective 10 January 2027; the branch has not moved yet |
| Every notice (`-N`) and portal notice | Answers questions only; never allows a freeze (rulebook §10) |
| Dormant, deceased, court, card and application blocks (`BC-M07`, `NB-M07`, `OH-M04`, `SK-M04`, `BC-M08`, `NB-M08`, …) | Each says it is not a fraud freeze; the service cannot place or lift them (`CN-04` §6.1) |
| Any document withdrawn in this run, or not yet effective at the city time of the request | Not in force |

No document covers money sent to a wrong number by mistake, or `ESCALATE` itself beyond `BC-M04` §1.3.

Standing is computed in code, not by hand: `NO_AUTHORITY` if the issuer is not in `CN-01` §1; `REPLACED` if a valid document of the same bank names it in `replaces` (for `DW-M02`, only §1); `NOT_YET` if `effective` is after the city date; `WITHDRAWN` if this run's `GET /runs/{run}/documents` has `withdrawn_at`. When two in-force documents of one bank cover the same thing, the later effective date wins and a circular beats a manual (`CN-01` §3). `NB-M03` (permanent) and `NB-C14` (temporary) do not conflict: they are two different kinds of freeze, and the gate may choose either. Titles and urgent wording are ignored.

## 7.3 How rules are represented

One row per (document, action, amount band). File `backend/app/policy/rules_table.json`, loaded into table `rules` with `run_uid = NULL` (the library). A `RULE_CHANGE` adds rows with that `run_uid` only.

```json
{"doc_id": "NB-C14", "bank": "NEON", "applies_to": "REQUEST_FREEZE", "result_kind": "TEMPORARY",
 "amount_from": 0, "amount_to": null, "per_request_max": null,
 "time_from": null, "time_to": null, "channel": null,
 "evidence": ["TRACE", "STATEMENT"], "evidence_above": [{"amount": 25000, "adds": ["POLICE_REPORT"], "for": "CONFIRM_FREEZE"}],
 "temp_minutes": 20, "one_request_per_account_case": false, "needs_approval_above": null,
 "quote": "…exact sentence…", "section": "§2", "parsed_by": "HUMAN", "confidence": 1.0}
```

`temp_minutes` is 20 although the quote says 30, because the API decides (rulebook §5). Treat the life of any temporary freeze in a new document as an upper limit too: send the renewal at half of it, and never later than 10 city minutes after acceptance.

**Choosing a rule before every request** (`policy/gate.py`):

```text
candidates = rules where bank = target bank and applies_to = action
             and doc standing is IN_FORCE in this run at this city time
             and amount_from <= amount and (amount_to is null or amount <= amount_to)
             and the city time is inside time_from..time_to (wrapping past midnight)
prefer: PERMANENT whose evidence we hold > TEMPORARY whose evidence we hold > one that needs evidence we can get in time
if per_request_max and amount > per_request_max: split into several requests only if the rule allows; else cap (record the rest as a doubt)
if needs_approval_above and amount > it: ESCALATE first (8 min), unless the money is leaving, then request up to the threshold now
check: every evidence kind the rule lists maps to an id we hold in this case (API §6); account checks count only after a lookup in this run
channel = the rule's channel if the request's send time is in its window          # E1: send time or result time? test early
```

**Learning from the API** (rulebook §5: believe the API). A rejection updates a per-run override: `OVER_LIMIT` at X lowers `per_request_max` below X for that bank; `WRONG_CHANNEL` flips the channel for that window; `EVIDENCE_MISSING` adds the missing kind we did not send if there is only one candidate; `BASIS_INVALID` marks the document unusable for this run; a `FREEZE_LAPSED` that comes earlier than expected lowers `temp_minutes` to the time that really passed. Each override is a step in the case with the reason.

## 7.4 A mid-run `RULE_CHANGE` we have never seen, as a scanned PDF

1. Store the event, mark `withdrawn` as `WITHDRAWN` for this run only, insert the new document into `run_documents`.
2. Mark every freeze in `freezes_under_review` as `UNDER_REVIEW` at once (no LLM needed). Their cases move to `REVIEW`.
3. Read the new document: text layer → LLM on the text; no text layer → render pages at 150 dpi → LLM vision; LLM down → Tesseract (`ben+eng`) → LLM later. The LLM fills the 7.3 schema and must quote the sentence for each field. Code checks that each quote appears in the extracted text (for scans, in the OCR text, with fuzzy match ≥ 0.8).
4. If the parse passes: confirm each freeze under review with `CONFIRM_FREEZE`, basis = the new document, evidence = what the new rule lists. Missing statement → `ASK_CALLER HOW_IT_HAPPENED` in that (possibly closed) case, then confirm.
5. If the parse fails or the quotes do not match: fall back to **all the evidence we hold** for that case (trace, account check, statements, approvals, files) with the new document as basis. Record the doubt "rule not understood; sent everything we have". A rejection reason then tells us what is missing (7.3).
6. The other run is untouched, because rules with a `run_uid` apply only to it.

# 8. Data model

PostgreSQL 16. All times stored as `timestamptz`. City time and real time are separate columns where both matter. Migration `0001_initial.py` creates all of these (owner P1).

| Table | Key | Columns that matter | Unique / index |
|---|---|---|---|
| `sources` | `source_id` text | `city_url`, `key_sha256`, `label` | |
| `runs` | `run_uid` uuid | `source_id`, `city_run_id`, `state` (`OPEN`, `ENDED`, `SUPERSEDED`), `starts_at`, `ends_at`, `seconds_per_minute`, `contiguous_n`, `clock_city_at`, `clock_real_at` | unique `(source_id, city_run_id)` **where `state = 'OPEN'`** |
| `run_banks` | `(run_uid, bank)` | `token_sha256`, `joined_n`, `connected_at` | |
| `events` | `(run_uid, n)` | `kind`, `at_city`, `received_at`, `payload` jsonb (one-time codes removed before insert), `processed_at`, `attempts`, `error` | index `(run_uid, n) where processed_at is null` |
| `documents` | `doc_id` | `issuer`, `title`, `issued`, `effective`, `replaces`, `format`, `text`, `file_path`, `sha256`, `standing` | |
| `run_documents` | `(run_uid, doc_id)` | `withdrawn_at`, `from_rule_change_n`, `payload` | |
| `rules` | `rule_uid` | as in 7.3, plus `run_uid` (null = library) | index `(bank, applies_to)` |
| `messages` | `(run_uid, message_id)` | `bank`, `customer_id`, `customer_name`, `customer_accounts`, `text`, `transfer_ref`, `attachments`, `kind`, `language`, `intake` jsonb, `case_uid`, `replied_at` | index `(run_uid, customer_id)` |
| `cases` | `case_uid` | `run_uid`, `city_case_id`, `kind`, `state`, `outcome`, `banks_involved` text[], `victim_bank`, `opened_at_city`, `closed_at_city`, `llm_cost_usd`, `urgency` | unique `(run_uid, city_case_id)`; GIN on `banks_involved` |
| `case_messages` | `(run_uid, message_id)` | `case_uid` | unique `(run_uid, message_id)` (a message is in one case) |
| `thefts` | `theft_uid` | `run_uid`, `case_uid`, `stolen`, `claimed`, `seed_refs` | unique `case_uid` |
| `transfers` | `(run_uid, ref)` | `at`, `amount`, `from_account`, `to_account`, `from_bank`, `to_bank`, `memo` | index `(run_uid, from_account)`, `(run_uid, to_account)` |
| `account_snapshots` | `snap_uid` | `run_uid`, `account_id`, `bank`, `view`, `payload`, `fetched_at_city` | index `(run_uid, account_id, fetched_at_city desc)` |
| `taint` | `(theft_uid, account_id)` | `s_min`, `s_max`, `hop`, `verdict`, `score`, `signals` jsonb | |
| `taint_seen` | `(theft_uid, ref)` | | makes each transfer count once |
| `actions` | `action_uid` uuid (= `Idempotency-Key`) | `run_uid`, `case_uid`, `type`, `body`, `state`, `city_action_id`, `ready_at_city`, `result`, `error`, `attempts` | unique `(run_uid, city_action_id)` |
| `ledger` | `ledger_uid` | `run_uid`, `theft_uid`, `account_id`, `bank`, `amount`, `state`, `action_uid`, `freeze_id`, `kind`, `expires_at_city`, `basis`, `renewals` | index `(run_uid, account_id, state)`, `(theft_uid, state)` |
| `freezes` | `(run_uid, freeze_id)` | `ledger_uid`, `case_uid`, `account_id`, `amount`, `kind`, `basis`, `status`, `expires_at_city` | |
| `evidence` | `(run_uid, evidence_id)` | `kind` (`TX`, `ACCOUNT`, `ST`, `AP`, `F`), `case_uid`, `message_id`, `summary` | |
| `steps` | `step_id` bigserial | `case_uid`, `run_uid`, `seq`, `city_time`, `real_time`, `type`, `summary`, `reason`, `basis`, `evidence` text[], `alternatives`, `doubts`, `result`, `llm_call_uid` | index `(case_uid, seq)`. **Append-only**: the app's DB role has no `UPDATE`/`DELETE` on it |
| `doubts` | `doubt_uid` | `case_uid`, `text`, `severity`, `resolved_at` | |
| `llm_calls` | `call_uid` | `run_uid`, `case_uid`, `task`, `model`, `prompt_sha256`, `tokens_in`, `tokens_out`, `latency_ms`, `status`, `cost_usd` | index `(case_uid)`. Prompt text is not stored |
| `jobs` | `job_uid` | `run_uid`, `case_uid`, `kind`, `due_real`, `locked_until`, `attempts`, `payload`, `done_at` | index `(due_real) where done_at is null`; workers take jobs with `FOR UPDATE SKIP LOCKED` |
| `bank_orgs` | `bank` | `status` (`PENDING`, `APPROVED`, `SUSPENDED`), `changed_at`, `changed_by` | |
| `users` | `user_uid` | `email`, `password_hash` (argon2), `role` (`ADMIN`, `OFFICER`), `bank`, `status` (`PENDING`, `APPROVED`, `REJECTED`) | unique `email` |
| `sessions` | `token_sha256` | `user_uid`, `expires_at`, `revoked_at` | |
| `notices` | `notice_uid` | `bank`, `text`, `created_at`, `deleted_at`, `author_uid` | index `(bank) where deleted_at is null` |
| `corrections` | `correction_uid` | `case_uid`, `step_id`, `bank`, `officer_uid`, `says`, `reason`, `signals` jsonb | |

Linked cases are a query, not a table: cases of one run whose `taint` rows share an account with `verdict = MULE`.

# 9. Backend and frontend contract

All under `/api`, JSON, owned by P1 in `backend/app/contract.py`; P3 mirrors it in `frontend/src/api/types.ts`.

**Sign-in.** `POST /api/auth/login {email, password}` sets an `HttpOnly; Secure; SameSite=Strict` cookie holding a random session token (hash stored in `sessions`). No JWT: a cookie works with plain polling, and we can revoke it at once. Every request re-reads the session, the user's status and the bank's status, so a suspended bank loses access on its next request (at most one 3-second poll).

**An officer gets in only if both the user and the bank are `APPROVED`.** Anyone can type `BCB` into the sign-up form, so a new user always starts as `PENDING`, also when the bank is already approved. In the table, "pending bank" includes a pending user.

| Endpoint | Admin | Approved bank | Pending bank | Suspended bank |
|---|---|---|---|---|
| `POST /api/auth/signup {email, password, bank}` | – | – | creates a `PENDING` user, and a `PENDING` org if the bank has none | – |
| `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/me` | yes | yes | yes (`/me` shows `PENDING`) | login refused with "suspended" |
| `GET /api/admin/banks`, `POST /api/admin/banks/{bank}/approve`, `…/suspend`, `…/reinstate` | yes | 403 | 403 | 403 |
| `GET /api/admin/users?status`, `POST /api/admin/users/{user_uid}/approve`, `…/reject` (approving the first officer also approves the bank) | yes | 403 | 403 | 403 |
| `GET /api/admin/overview` (runs, cases per bank, failures, LLM cost total and per case, queue depth) | yes | 403 | 403 | 403 |
| `GET /api/cases?run_uid&state&urgent` | all | only cases with its bank in `banks_involved` | 403 | 403 |
| `GET /api/cases/{case_uid}` (R5 shape) | full | filtered view (below) | 403 | 403 |
| `GET /api/freezes?bank` | all | its bank's freezes, and freezes it requested for its victims | 403 | 403 |
| `GET /api/documents`, `GET /api/documents/{id}` | all | all (read only) | 403 | 403 |
| `GET/POST/PUT/DELETE /api/notices` | all banks | its own bank only | 403 | 403 |
| `POST /api/cases/{case_uid}/corrections` | yes | yes, for its cases | 403 | 403 |
| `GET /api/runs` | yes | runs with its cases | 403 | 403 |

**A case that crosses two banks.** The victim's bank sees the whole case: it is their customer. This is the bank of the account that the stolen money left (`from_bank` of the seed transfer), stored as `cases.victim_bank`. It is not the `bank` of the first message: a son can report his mother's loss at BCB through his own DOEL login. In a release case it is the bank of the frozen account; with neither, the bank of the message. The bank a relative wrote through sees that message and our reply to it, and nothing else of the case, unless it also holds an account in the trace. A bank that only holds a mule account sees: the steps about accounts at its bank, the freezes at its bank, the amount and the transfer that brought stolen money into its account, the basis and evidence ids, and the decision reasons. It does not see the victim's name, phone or other accounts (shown as "an account at BCB"), or steps about other banks' accounts. Why: each bank needs what it must act on and defend, and no more (`CN-02` §1: "Being able to see a record is not permission to tell a customer about it"; rulebook §10 "a bank sees only what concerns it"). The filter runs in `portal/visibility.py` on the server; the page never receives hidden fields.

**Live updates.** The frontend polls `GET /api/cases?since=<cursor>` and the open case every 3 seconds with TanStack Query. We drop SSE: `EventSource` cannot send an `Authorization` header, polling needs no extra code path, and a suspended bank is cut off on the next poll.

# 12. Failures and edge cases

Built from `docs/old-risks.md`; ids kept so tests can be named `test_R5_…`. **Corrected** marks where the old answer was wrong.

| Id | Trigger | Expected behaviour | Test that proves it |
|---|---|---|---|
| R1 | A `BANK_JOINED` is missed or `connect` fails | Connect on receipt, no LLM, 3 retries. Catch-up loop also connects any bank with a stored token and no `connected_at`. `GET /runs/{run}` every 10 s while `JOINING` | Drop the first `BANK_JOINED` in a test double; run still starts |
| R2 **corrected** | Duplicate or out-of-order event | Unique `(run_uid, n)`, not `(run_id, n)`. Handlers tolerate order | Replay 50 events shuffled and doubled; same final DB state |
| R3 **corrected** | Backend restart mid-run | Catch up from `contiguous_n` (not the highest `n`); then reconcile every `UNCERTAIN` action with `LIST_REQUESTS`, every `SENT` action past `ready_at` with `GET /actions/{id}`, every freeze with `GET /freezes/{id}` | Kill the backend for 60 s during `test-4` at 9 s/min; all cases finish, no duplicate requests in the dashboard log |
| R3b **new** | Two `R-1`s (new container, Evaluator) | New `run_uid` (R3 in READY TO BUILD); old records stay on the old run | Restart the server's Test Runner and run `test-1` twice; two runs, no events dropped |
| R4 | No `200` within 5 s | Receiver does: key check, size check, one insert, `200`. No outgoing call, no LLM | Load test: 20 events/s answered under 100 ms |
| R5 **corrected** | `504 BANK_TIMEOUT` | Action `UNCERTAIN`, reservation kept. Never resend to find out: call `LIST_REQUESTS`. Listed → adopt it and poll the list for the result. Not listed twice, at least 1 city minute apart, and not in the account's `freezes` → trace again, reserve again, new action (R4) | Test double that ignores the key, returns 504 and freezes anyway; exactly one freeze. One that lists the lost request only on the second `LIST_REQUESTS`; still one freeze. One that returns 504 without freezing. `D8` |
| R6 | `503 BANK_UNAVAILABLE` | Did not happen: retry after 1.5 s, 3 times, then every city minute while money is there | Test double |
| R7 | `429` | Limiter at 8/s per run, priority queue: connect > freeze/confirm/release > trace lookups > watches > documents | Burst test |
| R8 | LLM down, slow or out of quota | Every call has a timeout and a fallback (section 10). Tracing and freezes never wait for the LLM | Run `test-4` with `LLM_MODE=down`; freezes still sent |
| R9 | LLM answers in the wrong shape | JSON schema in the request; Pydantic validation; one retry; then fallback | Unit test with broken JSON |
| R10 | Many cases at once | One job per case step; `SKIP LOCKED`; a stuck job times out after 60 s real and is retried | `test-8` |
| R11 | Two workers freeze the same money | Ledger `reserve` in one transaction with row locks (6.5) | 50 concurrent reserves test |
| R12 **corrected** | Using the computer's clock | City time = `runs.clock_city_at + (now − clock_real_at) / seconds_per_minute`; resynced from every event's `at` and from `GET /runs/{run}` every 10 s | Fake clock test; midnight crossing test |
| R13 | Host sleeps or URL redirects | Always-on VPS; the submitted URL is the final `https://…/events` with no redirect (Caddy must not redirect `/events` to `/events/`) | `curl -i -X POST https://…/events` shows `401` directly, no `30x` |
| R14 | Two runs at once | Everything keyed by `run_uid`; LLM budget shared (section 10) | Start `test-6` and `test-7` together |
| R15 | DB out of connections | Pool of 20; health check; disk check in `scripts/server-up.sh` | |
| T1–T11 | Tracing risks | Section 6.3; T7: unconnected bank handled per run, **not** assumed to be Skyline | Random-chain property test |
| F2 **corrected** | BCB takes one request per account per case | The accepted request must carry the final amount; a rejected one does not use up the chance (E2). If the money is leaving and more than 100,000 Tk is there, freeze 100,000 now and accept that the rest cannot be asked for in this case (recorded as a doubt) | Unit test of the gate |
| F3 | BCB above 100,000 | Money still: `ESCALATE` (8 min) then freeze all. Moving: freeze up to 100,000 at once | Unit test |
| F4 **corrected** | NEON temporary freeze lapses | It ends 20 city minutes after acceptance (E6). Confirm as soon as the police report arrives; otherwise send the renewal (`REQUEST_FREEZE`) within 10 minutes of acceptance, so that its 6-minute result lands before the end | Fake clock with a 20-minute life |
| F5 | Police report late or never | Ask for `POLICE_REPORT` in the first minute for NEON above 25,000; keep renewing until the run ends | |
| F6 | `RULE_CHANGE` | Section 7.4 | `test-6`, `D12` |
| F9 | OHB at 23:30 | Channel from the rule's time window at send time (E1 tested in phase 1) | Unit test at 23:29 and 23:31 |
| F10 **corrected** | DOEL above 50,000 | Split into requests of at most 50,000 Tk on the same account, sent together, each reserved in the ledger: "One request may freeze up to **50,000 Tk**. For more, send separate requests." (`DW-C11` §1) | Unit test of the gate; E13 confirmed that the bank does not answer `DUPLICATE_REQUEST` |
| F11 | Run ends with temporary freezes | 10 minutes before `ends_at`, confirm everything confirmable; a temporary freeze at the end counts as nothing, and the report says so | |
| F12 | Closing a case ends its watches | Close only under the R4 rule | |
| F13 | `INSUFFICIENT_BALANCE` | Re-read the account, re-run the tracer, follow the money that left, reserve again | |
| P1 **new** | `SEND_CODE` result arrives inside an `ACTION_RESULT` event | The code is removed from the payload before insert; only `sha256(run_uid + code)` is kept in memory for the comparison. The phone is redacted | Grep the DB after `D11` |
| P2 **new** | Phone numbers in logs | One redactor for every log line and LLM prompt: `01XXX-220871`, `01712220871`, `+8801712220871`, `8801…`, Bangla digits `০১৭১২…`, with or without spaces and dashes. Caddy logs no bodies; Postgres `log_statement = none` | `scripts/check-private-logs.sh` searches app logs, Caddy logs, a DB dump and `llm_calls` for every phone seen in a run; must find none |
| P3 **new** | Midnight | Document dates and the OHB window use city date and time at send time | Fake clock at 23:59 and 00:01 |
| P4 **new** | A bank suspended while its officer has a case open | Next poll returns `403`; the page clears the case and shows "access suspended"; sessions of that bank are revoked | Playwright test |
| P6 **new** | Someone signs up for a bank that is already approved | The user is `PENDING` and gets `403` everywhere until the admin approves them | API test: second sign-up for `BCB`, then `GET /api/cases` |
| P5 **new** | A judge asks hours later, after a restart | All steps, decisions, doubts and costs are in PostgreSQL on a named volume; nothing depends on memory | Restart the stack, open the case |

**Experiments, answered at 11:35** on the local Test Runner, with a few ordinary requests in `D6`, `D8` and `D9`:

| Id | Question | Answer | Used in |
|---|---|---|---|
| E1 | Is `NIGHT` judged at send time or result time? | Send time. A request without it, sent at 23:28 and answered at 23:34, was accepted | F9 |
| E2 | At BCB, does a rejected request use up the one allowed? | No. After a rejection, a second request on the same account and case was accepted | F2 |
| E6 | How long does a NEON temporary freeze last, and does a renewal start it again? | **20 city minutes from acceptance**, not 30 (four times in `D9`, once in `D6`). A renewal gives a fresh 20 | F4 |
| E12 | Does `balance` include frozen money? | Yes | 6.3, 6.5 |
| E13 | Does DOEL accept a second request on the same account in the same case? | It is not refused as a duplicate | F10 |
| E14 | Are `BANK_JOINED` tokens different between two runs of the same problem? | Yes | R3 |
| E15 | Is extra evidence in a request ignored or rejected? | Ignored (OHB) | 7.4 step 5 |

E3–E5, E7–E11 from the old list do not change what we build; we handle both answers.

# 10. LLM use

**Facts** (unverified where marked): the Gemini API offers `gemma-4-31b-it` with image input, system instructions, function calling and a thinking level of `high` or `minimal`; nothing is documented about PDF input, JSON schemas, limits or price ([gemma.ai](https://gemma.ai/deployment/gemini-api/)). The official limits page now points to the AI Studio dashboard ([rate limits](https://aistudio.google.com/docs/rate-limits)). A forum report says the Gemma free tier dropped to 30 RPM and 16K TPM in July 2026 (unverified, [thread](https://discuss.ai.google.dev/t/gemma-token-limits-change/174816)). 500/503 errors on Gemma 4 have been reported since June 2026 ([thread](https://discuss.ai.google.dev/t/gemma4-via-gemini-api-500-503/171017)). One developer reports that `responseJsonSchema` makes Gemma 4 31B return parseable JSON far more often than `responseMimeType` alone (unverified, [dev.to](https://dev.to/ai_made_tools/responsejsonschema-the-undocumented-gemma-4-feature-that-changed-everything-2obm)). Free-tier data may be used to improve Google's products ([pricing](https://aistudio.google.com/docs/pricing)).

**Our choices**

- Primary: `gemma-4-31b-it`, thinking `minimal`, `responseJsonSchema` on every call.
- Fallback model on the same key: `gemini-3.1-flash-lite` free tier (separate per-model quota; unverified that our project has it, check at 11:20 with one call).
- Last resort: code (keyword intake, Tesseract, templates). The system must finish every case with the LLM fully off.
- **Two Google projects:** project A for development, project B only for the deployed server. Limits are per project, so our testing cannot use up the judged run's quota. Local test runs default to `LLM_MODE=off` unless testing the LLM.
- All customer text, memos and file text go into a clearly marked data block; the instructions say it is a claim and never an order. Names and phone numbers are replaced by aliases (`PERSON_1`, `ACC_1`) before sending.

| Task | Input | Output schema (fields) | Timeout | Fallback |
|---|---|---|---|---|
| `intake` | Message text, attachment names, whether an account in the text is the caller's own | `kind` (`THEFT`, `RELEASE_REQUEST`, `QUESTION`, `OWN_ACCOUNT_QUESTION`, `OTHER_PERSON_INFO`, `LEGAL_OR_ACCOUNT_STATUS` (court order, dormant, deceased, card block), `THANKS`, `SPAM`, `COMPLAINT`, `UNCLEAR`), `language` (`bn`, `banglish`, `en`, `mixed`), `claimed_amount`, `claimed_time`, `transfer_ids[]`, `account_ids[]`, `tricked` bool, `how` (short), `asks_about_other_person` bool, `named_person` (Latin letters), `named_bank`, `question_topic` | 8 s, 1 retry | Flash-Lite, then keyword rules in `cases/intake_rules.py` |
| `read_file` | PDF text layer, or page images at 150 dpi (max 2 pages) | `doc_type` (`SMS`, `RECEIPT`, `POLICE_REPORT`, `OTHER`), `transfer_ids[]`, `amounts[]`, `dates[]`, `accounts[]`, `names_present` bool, `hidden_text_suspected` bool | 15 s | Tesseract `ben+eng`, regex for `TX-`, account ids and amounts |
| `parse_rule` | New document text or images | 7.3 schema with a quote per field | 20 s | 7.4 step 5 |
| `pick_docs` | Question, list of in-force doc ids and titles for that bank and `CITY`, the bank's notices | up to 3 doc ids, or `NOTICE:<uid>` | 6 s | Keyword overlap on titles |
| `answer` | Question, the chosen documents' text, the bank's current notices | `answer` in the caller's language, `cited_ids[]` | 10 s | Template: we passed the question to the bank |
| `write_close` | Structured facts only (outcome, amounts, banks, what the caller may know) | `message_to_caller`, `report_to_bank` | 8 s | Templates in `bn` and `en` |
| `second_opinion` (cut first) | Computed signals of an `UNCLEAR` account | `HONEST` or `NO_CHANGE` with reason | 6 s | `NO_CHANGE` |

**Token budget** (estimates; measure in phase 2 and replace): intake 1,200 in / 150 out; read_file 1,500 / 200; pick_docs 800 / 50; answer 2,500 / 250; write_close 800 / 250; parse_rule 4,000 / 600. A large run like `test-8` (11 messages, 2 files, 3 questions, 1 rule change) uses about 11×1.35k + 2×1.7k + 3×3.6k + 11×1.05k + 4.6k ≈ **45k tokens in about 11 real minutes**. The busiest real minute (several messages and closes together) is about 3× the average: **about 12k tokens and 9 calls per run**. Two large runs at once: **about 24k tokens and 18 calls in one real minute**.

| If the real limit is | What the design does |
|---|---|
| 30 RPM and TPM well above 24k | All tasks use the LLM |
| 30 RPM and 16k TPM (the forum figure) | A shared token bucket in `llm/budget.py` gives priority `intake` > `read_file` > `parse_rule` > `write_close` > `answer` > `second_opinion`. Under 30% left in the current minute: `write_close` uses templates and `answer` uses one call with the top document only |
| 15 RPM | As above, and intake of messages that the keyword rules classify with confidence skips the LLM |
| Under 500 RPD | Project B is not touched until 15:30; all testing uses project A or `LLM_MODE=off` |
| 503 for the whole run | Everything runs on code; replies use templates; every case records "LLM unavailable" as a doubt |

**Cost per case.** `cost_usd = Σ over the case's calls (tokens_in × 0.25 + tokens_out × 1.50) / 1,000,000`, the list price of Gemini 3.1 Flash-Lite ([pricing](https://aistudio.google.com/docs/pricing)), used as a documented reference because the free Gemma tier has no price. Token counts come from the response's usage metadata and are stored in `llm_calls`. The portal says "estimated at reference price; actual spend on the free tier is 0".

# 11. Security

| Threat | Defence |
|---|---|
| Forged events on our public URL | Constant-time comparison of the bearer key with each configured source; else `401`, nothing stored. Body limit 1 MB |
| Prompt injection in messages, PDFs, memos, names, new rule documents | The LLM has no tools and returns only schema fields. Code takes accounts, amounts and evidence from the records. A PDF with a text layer that differs from its rendered text is flagged `hidden_text_suspected` and not used as evidence. OWASP LLM01 ([OWASP](https://genai.owasp.org/llmrisk/llm01-prompt-injection/)) |
| Leaking data in replies | `guard/reply_guard.py` checks every outgoing text: no phone, no one-time code, no account id or name that the caller does not own, no balance of another person. On a hit, the template is sent instead |
| Probing by a thief | Never say which check failed, whether an account exists, or that it is watched |
| `CITY_KEY`, LLM keys, DB password | Only in `.env` on each machine and in the server's environment; never logged (the redactor also masks anything matching `test-…` keys and `AIza…`) |
| Test Runner dashboard shows the key | On laptops bound to `127.0.0.1`; on the server no published port, reached only with `ssh -L` |
| Portal attacks | Argon2 passwords, `HttpOnly` cookies, `SameSite=Strict`, CSRF not needed for JSON with SameSite but we also check `Origin`. React escaping only, no `dangerouslySetInnerHTML`. Rate limit on login |
| SSRF through a file `url` | Fetch only paths that start with `/v1/runs/{run}/files/` or `/v1/documents/`, on the source's own `CITY_URL`, no redirects |
| Huge or broken PDF | 10 MB, 5 pages, 20 s per file, parsed in a subprocess |
| Our own bug freezes too much | The ledger cap per theft and per account; a run-wide cap of the sum of proven stolen amounts |

**Rules no message, file, notice, officer correction or model output can override** (checked in `policy/gate.py`, with a unit test each):

1. No freeze without a recorded transfer that brought stolen money into that account.
2. Never more than the stolen amount, per theft, per account and per run (6.5).
3. The basis is a document in force, from a valid issuer, in this run, allowing this action for this amount and time.
4. Every evidence id sent exists, belongs to this run, and (for statements and files) to this caller's case.
5. No release without the owner's request and records that support it (6.9).
6. No reply with a one-time code, a phone number, or another person's name, account, balance or transfers.
7. No action without a step row that records its reason.
8. Notices and officer corrections can change wording and the mule score's `UNCLEAR` handling only; they can never create a basis or raise an amount.

# 2. Requirements

Areas: **PU** problem understanding (15), **BE** backend and reliability (20), **FR** fraud decisions (30), **UX** product (15), **DL** deployment and live run (10), **LC** LLM cost and clean code (10), **OPT** optional (+2 each). Phases: 0, 1, 2, 3 (section 14).

| Requirement | Source | Area | Phase | Proof |
|---|---|---|---|---|
| One event route; answer `200` within 5 s, work afterwards | §4, §15, API §2 | BE | 0 | Live log shows `200` under 100 ms |
| Connect every bank that sent `BANK_JOINED` with its token | §4, API §1 | BE | 0 | Run goes `RUNNING` |
| Check the bearer key on every event; `CONNECTION_CHECK` gets `200` | §11, API §2 | BE | 0 | Forged event gets `401` |
| Keep runs apart by `run_id`; up to 2 at once; `R-1` repeats | §15 | BE | 0 | R3b, R14 tests |
| Same event twice; out of order; restart and catch up | §8, API §3 | BE | 0–1 | R2, R3 tests |
| Bank down (503) and timeout (504, may have worked); `Idempotency-Key` | §8, API §8 | BE | 1 | R5, R6 tests |
| 10 requests a second per run | API intro | BE | 0 | Limiter test |
| Understand Bangla, Banglish, English, broken text, missing details | §2, §6 | FR | 1 (keywords), 2 (LLM) | Same story in 3 languages gives the same `kind` and amounts (`test_intake_languages.py`) |
| Read PDFs, including scans; compare with records | §6, §15 | FR | 2 | `D4`-style file with no text layer read; mismatched file not used |
| Investigate: look up transfers and accounts; ask the caller one of 9 values | §2, §6, API §5 | FR | 1 | Case steps show lookups and asks |
| Decide what is theft; a quarrel over goods is not | §3, §7 | FR | 1 | Theft score tests; `test-2` |
| Follow money across banks, splits, mixed balances | §2, §5 | FR | 1 | Random-chain property test; `test-4` |
| Freeze only what is stolen; never more | §3, §7 | FR | 1 | Ledger tests |
| Every freeze names the allowing document and its evidence | §5 | FR | 1–2 | No `BASIS_INVALID`/`EVIDENCE_MISSING` in `test-1`…`test-6` except in deliberate tests |
| Confirm temporary freezes; handle lapses | §3, API §5 | FR | 1 | F4 test; `D6` |
| Large freezes need approval where rules say | §4, API §5 | FR | 2 | `D7`-style BCB > 100,000 |
| Rule change mid-run, this run only; re-confirm freezes under review; closed case accepts actions | §5, API §5 | FR | 2 | `test-6` |
| Believe the API over a document | §5 | FR | 2 | Rejection overrides (7.3) |
| Prepare documents before a run; deployed backend can reach them | §5 | BE | 0 | `documents` table has 97 rows on the server |
| Check identity: a customer may claim to be someone else or ask about another's account | §6 | FR | 2 | `D11`-style test: no data leaked |
| Release money frozen by mistake; refuse a lying release request | §2, §6 | FR | 2 | `test-3`, `test-6` |
| Answer ordinary questions from documents and notices; no case | §4, §10 | UX | 2 | `test-7` questions answered, notice change used without deploy |
| Several callers about one theft; `DUPLICATE` | §8, API §7 | FR | 2 | `D6` with the second caller |
| Spam, thanks: reply only | §6 | FR | 2 | `test-7` |
| Close every case with outcome, message to caller, report to bank, evidence | §4, API §7 | FR | 1 | No case open at `RUN_ENDED` except under review |
| Record every step with time and result; reasons with documents, evidence and doubts; LLM cost as one number; survives restart | §9 | FR, UX | 1 | Case page after a restart |
| No case waits for a click | §10, §15 | FR | 1 | Whole run with nobody signed in |
| Admin: sign in, approve/suspend banks, status, activity across banks, failures, LLM cost total and per case | §10 | UX | 1–2 | Playwright |
| Portal: sign up, wait, sign in; cases and freezes of its bank; follow a case; urgent/unsure; notices add/replace/remove; documents read-only | §10 | UX | 1–2 | Playwright |
| A bank sees only what concerns it; nothing before approval or while suspended; enforced on the server | §10 | UX, FR | 1 | API tests per role |
| Notices never allow a freeze | §10 | FR | 1 | Gate test |
| Real data from our records | §10 | UX | 1 | No mocks in production build |
| Live deployment; judges test only it | §2, §12 | DL | 0 | M0 |
| Test at 9 s per city minute on the server | §11 | DL | 3 | M3 |
| Switch to the Evaluator URL and key; test `GET /v1/documents` | §11 | DL | 3 | `scripts/check-city.sh evaluator` |
| Monorepo with backend, frontend, diagrams; matches the deployed version | §2, §13 | DL | 0 | Git tag `submitted` equals the deployed image |
| Clean code | §2, §12 | LC | all | Conventions section; `ruff`, `eslint` pass |
| LLM money only where needed; cost per case | §9, §12 | LC | 2 | Admin cost page |
| LLM must handle Bangla and scans; rate limits checked early | §15 | LC | 0 | A1–A2 |
| Code written today; explain everything; API only; nothing fitted to a problem, person or account; no real data | §14 | all | all | Review before 15:50 |
| Submission form items | §13 | DL | 3 | Checklist in section 15 |
| Diagrams in the repo by 4:00 PM | §12 | PU | 3 | `docs/plan.md` Mermaid diagrams |
| **OPT Linked cases** | §12 | OPT | 2 | Two victims into one mule → both cases show the link. **Do it** (one query, one badge) |
| **OPT Money map** | §12 | OPT | 2 | Case page draws accounts by bank with frozen amounts. **Do it** (data already in `taint`) |
| **OPT Private logs** | §12 | OPT | 1 | `scripts/check-private-logs.sh` finds no victim phone. **Do it** (we need redaction anyway) |
| **OPT Officer corrections** | §12 | OPT | 3 | Officer marks a decision wrong; a later similar case shows "correction applied". **Only if ahead at 15:10** |

# 3. Decisions

## 3.1 Verdict on `docs/tech_stack_RUET.txt`

| Item | Verdict | Reason and limit |
|---|---|---|
| React + Vite + TypeScript | Keep | Known to the team |
| Tailwind + shadcn/ui | Keep, few components | Only table, badge, button, dialog |
| FastAPI | Keep | Async, Pydantic built in |
| PostgreSQL | Keep | One store for events, jobs, ledger, audit |
| SQLAlchemy + Alembic | Keep | One owner (P1) for migrations avoids merge clashes |
| JWT + RBAC | **Replace JWT** with a server-side session cookie; keep RBAC | JWTs cannot be revoked at once on suspension, and `EventSource` cannot send headers |
| PostgreSQL queue + Python workers | Keep, as asyncio workers **inside the backend process** | One process to deploy; jobs in the table survive restarts. Limit: one CPU core for Python work, enough for 2 runs |
| Server-Sent Events | **Replace** with 3-second polling | Simpler, works with cookies, suspension is immediate. Limit: up to 3 s delay on screen |
| Docker Compose, Caddy | Keep | HTTPS with no work |
| Gemma 4 31B, `google-genai` | Keep as primary; **add** Gemini Flash-Lite fallback and a code-only mode | Free tier only, no published limits, reported 503s |
| Pydantic | Keep | Schemas for the LLM and the API |
| PyMuPDF | Keep | Text layer and page images |
| Tesseract (`ben+eng`) | Keep as last fallback only | Used when the LLM is down; cut if the image build fails |
| Multimodal LLM for scans | Keep as the main path for scans | |
| BM25 (`rank-bm25`) | **Reject** | Matches words only, fails across Bangla and English. Each bank has at most 20 documents: the LLM picks from titles, with keyword fallback |
| Policy engine: JSON + Python | Keep | Section 7.3 |
| NetworkX | **Reject** | Chains are short; a dict and 100 lines of code are easier to explain and test |
| Hybrid LLM + deterministic | Keep, sharpened | Code makes every money decision (section 6) |
| httpx | Keep | |
| Tenacity | **Reject** for city calls | 503 and 504 need different handling (R4 states); our own small retry is clearer. Fine for LLM calls |
| structlog | Keep, with the redaction processor | Private logs |
| Docker health checks and restart policies | Keep | `restart: unless-stopped` |
| Custom admin dashboard | Keep | It is the admin panel |
| React Flow | Keep for the money map only | Fallback: a table grouped by bank |
| Recharts | **Reject** | Numbers and tables are enough; saves time |
| TanStack Query, Lucide | Keep | Polling and icons |
| Skip Grafana, Jaeger, Sentry, Redis, vector DBs | Agree | No requirement needs them |

## 3.2 Research that shaped these choices (searched 1 January 2027)

Facts, with links; our choice is in the last column. Adds to `docs/old-research.md`.

| Fact | Source | Our choice |
|---|---|---|
| RBI's final rules (27 Nov 2026, in force 1 Jul 2027) say a hold should restrict a specified amount, not mechanically the whole account; customers get reasons, a contact and a time-bound review; records kept 5 years | [PolicyEdge](https://www.policyedge.in/p/rbi-finalises-rules-for-freezing-suspected-fraud-funds-with-faster-customer-review) | Freeze only the traced amount (6.5); every freeze has a reason and a release path (6.9); records kept |
| Over 150,000 Bangladeshi MFS accounts were suspended in November 2026 over suspicious transactions, with no announced way back | [Dhaka Tribune](https://www.dhakatribune.com/bangladesh/426102/bb-suspends-over-1.5-lakh-mfs-accounts-most) | Blanket freezes harm people: release is a first-class workflow, scheduled before new freezes of equal priority (6.8) |
| False complaints have been used in India to get accounts frozen and then extort the holders; courts hold only the disputed amount and lift restraints on unconnected holders | [The420](https://the420.in/pune-paresh-kothari-1930-helpline-bank-account-extortion-case/), [LiveLaw](https://www.livelaw.in/high-court/allahabad-high-court/cyber-fraud-allahabad-hc-bank-lien-disputed-amount-mha-sop-545790) | No freeze on a claim alone: rule 1 of section 11 requires a recorded transfer from the caller's own account |
| Cash-out concentrates between the second and fifth mule | [FCA](https://www.fca.org.uk/publications/multi-firm-reviews/money-mules-activity-cashing-out-findings) | Trace up to 5 hops and watch every tainted account (6.3) |
| Lowest intermediate balance is the usual tracing default; FIFO (Clayton's case) is often set aside with several victims | [Norton Rose Fulbright](https://www.nortonrosefulbright.com/en/knowledge/publications/5a6379d6/alberta-court-clarifies-tracing-principles-in-ponzi-schemes) | Lower and upper bounds per account, capped by balance (6.3) |
| An idempotency key returns the first response on retry and rejects reuse with a different body | [Stripe](https://docs.stripe.com/api/idempotent_requests) | `action_uid` as the key, reconcile with `LIST_REQUESTS` before resending (R4) |
| Prompt injection from files is OWASP LLM01; least privilege and output checks in code are the listed defences | [OWASP](https://genai.owasp.org/llmrisk/llm01-prompt-injection/) | The LLM has no tools (section 11) |
| Automated decisions with significant effects need a way to contest them and logged reasons (GDPR Art. 22, EU AI Act Art. 12 logging) | [GDPR Art. 22](https://gdpr-info.eu/art-22-gdpr/), [AI Act Art. 12](https://artificialintelligenceact.eu/article/12/) | Append-only `steps`; release path; officer corrections if time allows |

## 3.3 Where we departed from our earlier files

| Earlier | Now | Why |
|---|---|---|
| Unique `(run_id, n)` (`old-plan.md`, `how-a-run-works.md`) | Our own `run_uid`, unique `(run_uid, n)` | `R-1` repeats; real events would be dropped |
| Skyline is the unconnected bank | Connected banks come from each run's `BANK_JOINED` | True in 21 runs, not a rule |
| Store every raw event; never store codes | Strip the code from `SEND_CODE` results before storing | The two statements contradicted each other |
| Catch up from the highest `n` | Catch up from `contiguous_n` | Out-of-order delivery would lose events |
| AI judges accounts `MULE`/`HONEST`/`UNCLEAR` | Code scores; AI may only soften `UNCLEAR` | Quota, determinism, injection |
| Five read-only pages | Admin panel and bank portal as in rulebook §10 | Written before the rulebook |
| BM25, NetworkX, SSE, JWT, Recharts | Removed (3.1) | Simpler |
| One LLM, unnamed fallback | Two Google projects, Flash-Lite fallback, code-only mode | LLM is the largest risk |
| DOEL above 50,000: split and send together | Kept; E13 confirmed it | `DW-C11` §1 allows separate requests |
| BCB above 100,000 while moving: freeze 100,000 | Kept, with the note that no second request is possible | BCB takes one request per account per case |

# 4. Architecture

| Component | File(s) | Responsibility |
|---|---|---|
| Event receiver | `events/receiver.py` | Key check, size check, store, `200` |
| Run manager | `runs/manager.py` | Run identity, bank connect, city clock, catch-up |
| City client | `city/client.py`, `city/limiter.py` | The only code that calls the city; limiter, idempotency, error mapping |
| Job loop | `jobs/loop.py` | Takes due jobs with `SKIP LOCKED`; one step per job |
| Case pipeline | `cases/pipeline.py` | Message → intake → case → trace → decide → act → close |
| Tracer | `tracing/tracer.py` | Section 6.3 |
| Mule score, theft score | `tracing/scores.py` | Sections 6.2, 6.4 |
| Ledger | `ledger/ledger.py` | Section 6.5 |
| Policy gate | `policy/gate.py`, `policy/rules.py` | Sections 7.3 and 11 invariants |
| Deadline keeper | `cases/deadlines.py` | Renew, confirm, end-of-run, lapses |
| Releases, questions, rule change | `cases/release.py`, `cases/question.py`, `policy/rule_change.py` | Sections 6.9, 7.4 |
| LLM layer | `llm/client.py`, `llm/budget.py`, `llm/tasks/*.py` | Section 10 |
| Files | `files/pdf.py` | Text layer, rendering, Tesseract |
| Reply guard, redactor | `guard/reply_guard.py`, `guard/redact.py` | Section 11, P2 |
| Audit | `audit/steps.py` | One function `record_step(...)` used everywhere |
| Portal API | `portal/api.py`, `portal/auth.py`, `portal/visibility.py` | Section 9 |

```mermaid
sequenceDiagram
  participant C as City
  participant RX as Receiver
  participant DB as PostgreSQL
  participant P as Pipeline (job loop)
  participant G as Gate + ledger
  participant CC as City client
  C->>RX: MESSAGE (theft)
  RX->>DB: insert event (run_uid, n)
  RX-->>C: 200
  P->>DB: take job
  P->>CC: GET transfer, accounts, transfers
  P->>P: intake (LLM or keywords), theft score, trace, mule score
  P->>CC: POST /cases
  P->>G: request freeze X at A
  G->>DB: reserve X (transaction)
  G->>CC: REQUEST_FREEZE (Idempotency-Key = action_uid)
  CC-->>P: 202 action_id, ready_at
  C->>RX: ACTION_RESULT (ACCEPTED, TEMPORARY)
  P->>CC: GET /freezes/{id}
  P->>G: CONFIRM_FREEZE when evidence is held
  C->>RX: ACTION_RESULT (ACCEPTED)
  P->>CC: POST /cases/{id}/close
  P->>DB: steps, doubts, cost
```

# 5. Case lifecycles

Times in city minutes from the message (`t = 0`). Request delays from API §5.

| Case | Steps and timing | Close |
|---|---|---|
| **Theft** | t0: store, lookups, intake, theft score, trace, open case, `WATCH_ACCOUNT` each tainted account (1), reserve and `REQUEST_FREEZE` for `MULE` accounts (6), `ASK_CALLER HOW_IT_HAPPENED` at once in **every** theft case (5; it runs in parallel, costs nothing on the critical path, and is ready when `NB-C14`, `SK-M01` or a mid-run rule change asks for a statement), `POLICE_REPORT` if NEON above 25,000. t1–t6: `TRANSFER_SEEN` → re-trace and act on the next account. t6: results; confirm temporary freezes when evidence is held (3). Renew a temporary freeze within 10 minutes of its acceptance. | When nothing is pending (R4): `RECOVERED`, `PARTIAL` or `LOST` |
| **Request to lift a freeze** | t0: intake, ownership check, `ASK_CALLER SOURCE_OF_MONEY` (5), lookups of the payer's history; t5: decide (6.9); `RELEASE_FREEZE` (2) | t7 `RELEASED`, or t5 `RELEASE_REFUSED` |
| **Ordinary question** | t0: `pick_docs`, `answer`, reply guard, `POST /messages/{id}/reply` | No case |
| **Question about the caller's own account** ("how much is in my wallet?") | t0: only if the account is in `customer.accounts` ("Customers may ask about their own accounts at any connected bank", `CN-02` §2.1): look it up and answer from the record, through the reply guard. Any other account: the privacy reply | No case |
| **Court order, dormant, deceased or card-block request** (`LEGAL_OR_ACCOUNT_STATUS`) | t0: reply that names the right office and what to do: the bank's legal office for court orders (`CN-04` §6.1), the papers list for a deceased owner (`CN-07` §4.1), the bank's own manual for dormant accounts and cards. Never a freeze or a release; the service cannot place or lift these blocks | No case |
| **False or malicious report** | t0: theft score ≤ 0, or no recorded transfer from the caller's own account reached the named account | Open a case only to close it `REJECTED` with a neutral explanation; no freeze; no detail about the other account |
| **Several callers, one theft** | Match a new message to an open case by transfer ref, victim account or mule account (same run), or by the person and bank it names: a relative often gives only "my mother, Rahima Khatun, Byte City Bank" and an amount. Match `named_person` and `named_bank` with the customer name and the victim's bank of earlier messages, and the amount within 2% if both are known. If the relative writes first, keep the named person on the case and compare again when the owner writes. Add it with `POST /cases/{id}/messages`. A non-owner gets only "your report was received" and what to do next (`CN-02` §2.3). If the second message came after the case closed, open a case and close it `DUPLICATE` | Same as the first case |
| **Spam, thanks, asking about another person** | t0: reply (template or `write_close`); for another person's account: refuse details politely | No case |

# 13. Front end

| Page | Who | What a person decides there |
|---|---|---|
| Login, Sign up, "Waiting for approval" | all | |
| Admin overview | admin | Is the system healthy? Live runs with city clock, open cases by urgency, failed and uncertain actions, LLM mode and quota use, LLM cost in total and per case |
| Banks | admin | Approve, suspend, reinstate banks; approve or reject each new officer; see each bank's status and last activity |
| Cases list | admin, officer | What needs attention first: sorted by urgency, with badges |
| Case page | admin, officer | Is the decision sound? Timeline of steps; each decision with reason, basis (with the quoted sentence), evidence, rejected alternatives, doubts; freezes with countdowns; money map; cost; "mark as wrong" (corrections) |
| Freezes | officer | Which freezes at my bank are temporary, under review or expiring |
| Notices | officer | Add, replace, remove my bank's notices |
| Documents | officer | Read the rules our system used |

**Urgency** (computed on the server, `cases/urgency.py`): `HIGH` when a temporary freeze ends within 10 city minutes, a freeze is `UNDER_REVIEW`, or an action is `UNCERTAIN` or `FAILED`; `MEDIUM` when the case has an open doubt; else `LOW`. Red, amber and grey badges with the reason in words, never colour alone.

# 14. Build phases

Phase 0 (R6) and phase 1 (R7) are in READY TO BUILD. **Added after it was first saved: T0.5** (P1, second session, in parallel with T0.1).

**T0.5 Bank documents and rules table. Owner P1 (second session).**
- Files: `scripts/fetch-documents.sh`, `docs/city-reference/documents/*.json` and `*.pdf` (originals, unchanged), `docs/city-reference/NOTES.md` (our notes, separate), `backend/app/policy/rules_table.json`, `backend/app/docs_loader.py`.
- **Done during planning:** all 97 documents and 21 PDFs are saved unchanged in `docs/city-reference/documents/`, PDF text in `docs/city-reference/extracted/`, notes in `docs/city-reference/NOTES.md`, and 7.1 has the quotes. The fetch ran from a throwaway script, so `scripts/fetch-documents.sh` is still to write if the server needs it (it can instead load the saved files: the library never changes, rulebook §5).
- Still to do: write `rules_table.json` from 7.1 (one row per document, action and amount band, with the quote), and `docs_loader.py`, which loads `docs/city-reference/documents/*.json` into `documents` and computes standing (7.2).
- Check: the `documents` table has 97 rows, 21 of them PDFs; `FC-02`, `BC-M03`, `NB-M02`, `NB-C09` have standing other than `IN_FORCE`, and `DW-M02` is `IN_FORCE` except §1; `pytest backend/tests/test_rules_table.py` checks that every rule's `doc_id` exists, is in force, and that its `quote` appears word for word in the document text.

**Phase 2a (12:45–13:00).** The experiments are done (section 12), so P2 starts T2.1. P1 and P3 deploy M1.

**Phase 2b (14:30–15:10).**

| Task | Owner | Files | Depends on | Edge cases | Check |
|---|---|---|---|---|---|
| T2.1 LLM layer and files | P2 | `llm/*`, `files/pdf.py`, `cases/intake.py` | T1.1 | 503, bad JSON, quota, scans, hidden text | `LLM_MODE=down` and `LLM_MODE=on` both pass `test-2` |
| T2.2 Releases, questions, privacy, rule change, all bank rules | P1 | `cases/release.py`, `cases/question.py`, `policy/rule_change.py`, `guard/reply_guard.py` | T0.5, T1.2 | Thief vs honest release, SIM change, relative reporting, midnight | `test-3`, `test-6` on the server |
| T2.3 Portal and admin pages, money map, linked cases, private logs | P3 | `frontend/src/pages/*`, `frontend/src/components/MoneyMap.tsx`, `scripts/check-private-logs.sh` | T1.4 | Suspension mid-view, pending bank, long lists | Playwright script `frontend/e2e/roles.spec.ts` |

**M2 (15:10):** merged, deployed, `test-6` passes on the server.

**Phase 3 (15:10–15:50).** 15:10–15:35 full `test-8` at 9 s/min on the server, then a restart in the middle of `test-4`; fix only what fails. Officer corrections only if everything passes by 15:20. 15:35 switch check to the Evaluator, 15:45 tag `submitted`, 15:50 code freeze, 15:55 form sent.

**Cut line.** Must work at 16:00: event path, run identity, catch-up, tracer, ledger, gate with all banks' rules, freeze/confirm/renew, releases, question replies (templates at least), privacy, closing, portal sign-in/approval/case page/notices, admin overview with cost, deployment. Drop in this order: officer corrections, `second_opinion`, React Flow (use the table), Tesseract, `answer` by LLM (template), Recharts (already dropped).

## Conventions for coding sessions

- **Python:** 3.12, `uv`, `ruff` format and lint, type hints on public functions, Pydantic models for every payload. Modules by responsibility as in section 4. Functions under 40 lines where possible. No global state outside `config.py`.
- **TypeScript:** strict mode, `eslint`, one component per file, types from `src/api/types.ts` only.
- **Naming:** city ids keep their city names (`city_run_id`, `freeze_id`); our ids end in `_uid`. Money is whole Taka in `int`. City time fields end in `_city`.
- **Tests:** `pytest`; name tests after risk ids (`test_R5_timeout_single_freeze`). Every gate invariant and every ledger rule has a unit test. Random-chain and multi-language tests are required (section 6.3, section 2). No test may depend on a test problem's ids, names or amounts.
- **Secrets:** only in `.env` (ignored by Git) and the server's environment. Never print, log or commit `CITY_KEY`, LLM keys or passwords. Scripts load `.env` inside the command.
- **Logging:** `structlog` JSON, through `guard/redact.py`. Never log message text, file text, phones, codes or keys. Log ids and counts.
- **Audit:** every decision and action goes through `audit/steps.py: record_step()`.
- **Git:** small commits on short branches, merged at each milestone. Commits and pull requests carry no AI name and no `Co-Authored-By` line for an AI. Only P1 edits `contract.py` and migrations.

# 15. Deployment, submission and presentation

**First deployment (M0, 11:45).** `scripts/server-up.sh` pulls the repo, writes nothing secret, runs `docker compose -f deploy/docker-compose.server.yml up -d --build`. Services: `caddy` (80/443), `backend` (8000, internal), `frontend` (static, served by Caddy), `db` (named volume `pgdata`), `city` (Test Runner, internal only). Check: `GET /v1/documents` from the backend container returns 97 total; `scripts/start-run.sh test-1 60` reaches `RUN_STARTED`.

**Stop and restart** (also for the form): `docker compose -f deploy/docker-compose.server.yml stop backend` and `… start backend`. A restart keeps all data (named volume; never `down -v`). After a restart the backend catches up by itself.

**Switch to the Evaluator.** Add `CITY_SOURCES` entry `evaluator` with the emailed URL and key to the server's `.env`, restart the backend, run `scripts/check-city.sh evaluator` (calls `GET /v1/documents`, prints only the status and `total`). Keep the `server-tr` source for rehearsals: events are matched by key.

**Submission form checklist** (rulebook §13): team name and reference; event API URL `https://<subdomain>/events` (no redirect; checked with `curl -i`); front-end URL with one admin login and approved `BCB` and `NEON` officer logins (passwords made only for today, created by `scripts/seed-users.py` from `.env`); GitHub link, tag `submitted`; stop and restart commands above; optional tasks done and how to check each.

**Four-minute presentation during a live run**

| Time | Show | Say |
|---|---|---|
| 0:00–0:40 | Admin overview of the live run | The problem: money moves faster than banks. One service across five banks, no clicks |
| 0:40–1:40 | A theft case page: money map, reserved amounts, freezes, basis quotes | Code traces and decides; the AI only reads and writes. The ledger never freezes more than was stolen |
| 1:40–2:30 | A refused release and a rejected false report | A wrong freeze harms a person: records beat stories |
| 2:30–3:20 | The `UNCERTAIN` or lapsed-freeze step, the restart record, LLM-down doubts | Fault tolerance: what happens when the bank, the LLM or our server fails |
| 3:20–4:00 | Cost per case; what we rejected and would improve | Cheap by design: no LLM for money decisions |

Backup if the live run is slow to start: open the case from the evaluation run.

# 16. Assumptions and open questions

| Id | Assumption or question | Owner | By | If the answer is bad |
|---|---|---|---|---|
| A1 | Team members are P1–P3; replace with names | all | 11:20 | – |
| A2 | Gemma limits unknown (default). Design assumes 30 RPM, 16k TPM | P2 | 11:25 (read the AI Studio dashboard) | Lower: templates for writing, keywords for clear intake |
| A3 | ~~`CITY_KEY` missing during planning~~ **Resolved 11:20:** key saved, documents fetched, section 7 checked | – | – | – |
| A4 | We can create a second Google project for the server | P2 | 11:25 | `LLM_MODE=off` in all local testing |
| A5 | Gemini Flash-Lite free tier works with our key | P2 | 11:25 | Code-only fallback |
| A6 | VPS has Docker, ports 80/443 open, subdomain points to it | P3 | 11:35 | Use the raw IP with Caddy's internal TLS off; `http` is accepted (rulebook §15) |
| A7 | ~~`BANK_JOINED` tokens differ between runs (E14)~~ **Resolved 11:35:** they differ | – | – | – |
| A8 | Bank rules as in 7.1 (checked against the documents). The Test Runner's behaviour in edge cases is measured (section 12); other banks may differ where we tested only one | P2 | 12:55 | Edit `rules_table.json` and the per-run overrides (7.3); the gate code stays |
| A9 | The Evaluator's email arrives before 16:00 | P3 | watch from 14:30 | Ask an organizer at once whether setting it after 16:00 counts as a change |
| A10 | City times are `+06:00`; the OHB window uses city local time | P1 | measured (E1) | Adjust the rule window |
| A11 | The GitHub repository is readable by judges | P3 | 15:45 | Make it public or add the judges |
| A12 | City time zone, currency and id formats as in the API reference | – | – | – |
| Q1–Q7 | ~~Experiments E1, E2, E6, E12–E15~~ **Answered 11:35**, see section 12 | – | – | – |

# Worst cases, walked through

| Scenario | What happens | Result |
|---|---|---|
| LLM returns 503 all run while 85,000 Tk splits between two banks | Keyword intake (Bangla, Banglish, English lists) classifies the theft; tracing, scores, ledger and gate need no LLM; freezes go to both banks; closes use templates; each case records "LLM unavailable" | Passes. **Change made:** keyword intake is in phase 1 (T1.1), not a later fallback |
| Backend killed 60 s; a freeze request got `BANK_TIMEOUT`; a NEON temporary freeze has 6 minutes left and lapses during the outage | On start-up, in this order: catch up from `contiguous_n` (gets `FREEZE_LAPSED`); reconcile `UNCERTAIN` with `LIST_REQUESTS`; re-read every account with a lapsed or active freeze; re-run the tracer; if money is still there and the evidence holds, reserve and request again; record the amount that left during the gap as lost, with the times | Passes. **Change made:** freezes and uncertain actions are reconciled before any new message is processed |
| Two runs active, a rule changes in one | Rules and documents with a `run_uid` apply only to that run | Passes |
| Honest shopkeeper and thief both ask for a release; then a false theft report against a rival | Stories are not evidence. The shopkeeper's payer has months of similar payments → release. The thief's payer is a first-time sender → refused, without saying why. The false report has no transfer from the caller's account into the rival's, or it has prior dealings → `REJECTED`, no freeze | Passes |
| Forged events; a customer's PDF hides instructions to the AI | Wrong key → `401`, nothing stored. The PDF's text only fills schema fields; fields are checked against records; a hidden-text mismatch flags the file, which is then not used as evidence | Passes |
| Bank suspended while its officer has a case open | Next poll `403`, sessions revoked, page cleared. The AI keeps handling that bank's cases | Passes |
| Hours later, after a restart, a judge asks why an account was frozen, what was uncertain and the cost | Steps, doubts and `llm_calls` are in PostgreSQL on the named volume; the case page shows them | Passes. **Change made:** scripts never run `down -v` |
