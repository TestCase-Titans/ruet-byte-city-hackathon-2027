# 3. Implementation plan

Read first: [the problem](RUET_HACKATHON.md). See also [research](old-research.md) and [risks](old-risks.md). Ids such as R5 or S1 refer to the risks file.

API facts here come from the official API reference. Everything else is our design, and may change if a test shows something better.

## Core idea

> **The AI understands, code decides what is allowed and acts, and the database remembers everything.**

Two paths run at the same time:

- **Fast path:** find the money and watch it. Ordinary code that never waits for AI.
- **Judgement path:** understand the message, the story and the account's behaviour. AI works here.

A freeze is sent when both agree. If the AI does not answer in time, code decides alone, but only in clear-cut cases.

## Stack

| Part | Choice |
|---|---|
| Backend | Python 3.12, FastAPI, httpx, Pydantic |
| Database | PostgreSQL 17, SQLAlchemy (async), asyncpg, Alembic |
| AI | Two models behind one interface: a fast one and a strong one. Provider not chosen yet |
| PDF | PyMuPDF to render pages, and a vision model to read them |
| Frontend | React, Vite, TypeScript, Tailwind, shadcn/ui, TanStack Query, React Flow |
| Live updates | Server-Sent Events (SSE) |
| Deployment | Docker Compose and Caddy (HTTPS) on one always-on server |
| Tests | pytest, Playwright |

Do not add Kafka, Redis, LangChain or a vector database. PostgreSQL serves as both job queue and memory.

## Architecture

```text
Byte City
   │ events                                ▲ lookups, actions
   ▼                                       │
[Event receiver] check key, store, 200  [City client] rate limit, retry, idempotency
   │                                       ▲
   ▼                                       │
[PostgreSQL] ◄───────────────────────────► │
   │                                       │
   ▼                                       │
[Run manager] tokens, city clock, missing events
   │
   ▼
[Case worker] one per case ──► [Tracer] money flow, watches
   │            │                          │
   │            ▼                          ▼
   │        [AI layer] intake, PDF, judge ──► [Policy gate] rules, evidence, limits ──► action
   │                                       ▲
   └──► [Deadline keeper] renew, confirm, end of run
   │
   ▼
[Decision log] ──SSE──► [Dashboard]
```

| Component | Responsibility | Risks covered |
|---|---|---|
| Event receiver | Check the key, store, answer `200` at once | R2, R4, S5 |
| Run manager | Connect banks, keep the city clock, reconcile every 5 s | R1, R3, R12, R14 |
| City client | The only place that calls the city's API | R5, R6, R7, S9 |
| Tracer | Money branches, lower and upper stolen amounts, watches | T1 to T11 |
| Policy gate | The only way to freeze, confirm or release | F1 to F13, S1, S16 |
| Deadline keeper | Temporary freezes, police reports, end of run | F4, F5, F11 |
| AI layer | Reads, judges and writes. Has no tools | R8, R9, S1, S2 |
| Reply guard | Checks every outgoing text for private data | S3, S6, S17, S18 |

## Timeline of a theft case

| City minute | What happens |
|---:|---|
| 0 | The message arrives and is stored. If it has a `transfer_ref`, tracing starts without waiting for AI |
| 0 | AI classifies the message. If it is a theft, open a case |
| 0 to 1 | Ask `HOW_IT_HAPPENED`, because Neon (`NB-C14`) and Skyline need a statement. If more than 25,000 Tk reached Neon, also ask for `POLICE_REPORT` |
| 0 to 1 | Watch every account that holds stolen money |
| 1 | Judge each account: mule or honest? If the evidence is enough, request the freeze |
| 1 to 7 | When money moves, do the same for the next account |
| 5 | The statement arrives; send the Neon temporary and Skyline requests |
| 7 | The first freeze takes effect |
| 18 to 20 | Renew a temporary Neon freeze, or confirm it if its evidence is ready |
| End | Outcome, reply to the customer, report to the bank, close the case |

## Tracing

For each account, keep `S_min` and `S_max`: the least and the most stolen money it could hold. For one outgoing payment `out`, with balance `B` just before it:

```text
stolen in the payment:  t_min = max(0, out - (B - S_min))     t_max = min(out, S_max)
left in the account:    S_min = max(0, S_min - out)           S_max = min(S_max, B - out)
```

- Rebuild `B` by walking back from the current balance through the later transfers.
- An incoming stolen payment adds its `t_min` and `t_max` to the receiver.
- At a bank that is not connected, `B` is unknown: use `t_min = 0`, `t_max = min(out, S_max)`, and leave `S_max` unchanged.
- The bounds of different branches are linked, so always cap the total frozen for one theft at the amount stolen.
- Process transfers in time order, each one once (T4).
- Stop a branch at `CASH`, an honest shop or a genuine agent (T5, T6).
- Keep one ledger per run, so two cases never claim the same money (R11, T8).

## Freeze decision

The policy gate asks these questions in order. One "no" means no freeze.

1. Did stolen money reach this account, with a transfer id to prove it?
2. Is the account **not** an honest shop, agent or regular payee?
3. How much can be frozen now? `min(stolen amount still here, free balance)`, and not zero.
4. Which document is in force and applies to this bank, amount and time?
5. Do we hold all the evidence that document asks for?
6. Is this money not already frozen in another case?

**Judging an account.** Code computes the signals: minutes until the money left, size compared with earlier months, number of first-time senders, share kept, SIM change, phone shared with another receiving account, flow in both directions, regular suppliers. AI reads them and answers `MULE`, `HONEST` or `UNCLEAR`, naming the signals it used. One signal alone is never enough for `MULE` (`CN-03`).

| Verdict | Action |
|---|---|
| `MULE` | Freeze, using `S_max` |
| `UNCLEAR` | Keep watching and gather more. If the money starts to leave, freeze `S_min`, because a freeze can be undone and lost money cannot (`CN-02`). Not if there are signs of an honest shop |
| `HONEST` | Do not freeze. Count that part as lost |

## The six AI tasks

| Task | Input | Output |
|---|---|---|
| Intake | The message | Type, amount, time, transfer id |
| PDF reading | Page images | Amount, transfer, date, names |
| Account judge | Signals computed by code | Verdict, reasons, arguments against |
| Rule reading | A new document | Structured rule with quotations |
| Question answering | That bank's documents in force | Answer and document ids |
| Writing | The facts of a decision | Explanation for the customer and the bank |

For all six: a fixed output schema, a timeout, a fallback, and untrusted text clearly separated from instructions. Reply in the customer's language.

For questions, choose 1 to 3 documents by bank and title. Any of the 97 documents may be needed, including charges, limits and complaints.

## Database

| Table | Holds |
|---|---|
| `runs` | Status, city clock, speed |
| `events` | Unique `(run_id, n)`, full event, processed or not |
| `documents`, `rules` | Documents per run, structured rules, in force or withdrawn |
| `messages`, `cases` | Messages, case state, outcome |
| `accounts`, `transfers` | Copies of records with the time they were read |
| `stolen_flows` | Which theft's money is in which account, lower and upper amount |
| `actions` | Unique idempotency key, status, result |
| `freezes` | Amount, basis, expiry, status |
| `evidence` | Which case it belongs to and where it was used |
| `decisions` | Append-only: facts, rule, reasons, rejected alternatives |
| `llm_calls` | Model, duration, cost, result; never a one-time code or a key |

## Dashboard

1. **Live run:** city clock, open cases, next deadlines
2. **Case page:** messages, money-flow graph, freezes, timeline
3. **Why this decision:** evidence, quoted rule, arguments for and against
4. **Results:** how much was saved or lost, and where
5. **AI log:** every AI step and how long it took

It must work from phone to desktop and load long lists in parts.

## Folders

```text
backend/app/
  api/        event receiver, dashboard API
  city/       client, rate limiter, schemas
  engine/     run manager, case worker, deadline keeper
  tracing/    money flow and amounts
  policy/     rules, evidence, policy gate
  ai/         the six tasks, prompts, fallbacks
  guard/      reply guard, redaction
  db/
backend/tests/
frontend/src/
deploy/       compose file, Caddyfile
```

## Phases

Each phase ends with a gate. Do not start the next phase until the gate passes.

| Phase | Work | Gate |
|---|---|---|
| **0. Foundation** | Git, Docker Compose, PostgreSQL, `.env`, test setup | One command starts everything |
| **1. Connection** | Event receiver, bank connection, clock, missing events, full recording. **No decisions yet** | `test-1` is fully recorded, and nothing is lost when the backend is killed and restarted mid-run |
| **2. Experiments** | Answer E1 to E12 | Every answer is written in the risks file |
| **3. Tracing** | Tracer, watches, amounts | Matches a hand-made calculation on recorded runs |
| **4. Rules and freezes** | Policy gate for five banks, deadline keeper, `RULE_CHANGE` | A passing test for every rule |
| **5. AI** | The six tasks and the reply guard | `test-1` to `test-4` finish without help |
| **6. Releases and questions** | Lifting freezes, identity checks, ordinary questions | `test-5`, `test-6`, and `D1` to `D12` |
| **7. Dashboard** | The five pages | Checked on phone and desktop |
| **8. Resilience** | The checklist below | Everything passes |
| **9. Rehearsal** | `test-7` and `test-8` on the real server at 9 seconds a minute | Three clean runs in a row |

Phases 0 to 4 need no AI key. If time is short, drop dashboard pages 4 and 5, never phases 1 to 4.

After phase 1, three people can work in parallel: phases 3 and 4, phases 5 and 6, and phase 7. Agree on the internal API schemas first.

## Phase 8 checklist

- [ ] Kill the backend mid-run and restart it
- [ ] Deliver every event twice and out of order
- [ ] LLM completely down; LLM 30 seconds late
- [ ] `BANK_TIMEOUT` and `BANK_UNAVAILABLE` at every bank
- [ ] 30 prompt injections in messages, PDFs, memos and names, in Bangla, English and Bangla in Latin letters
- [ ] A PDF with invisible text, a 100-page PDF and a broken PDF
- [ ] An event with a wrong key, and a very large event
- [ ] A wife asks for her husband's balance; a thief asks for a release, then asks which check failed; an honest shopkeeper asks for a release
- [ ] `RULE_CHANGE` while freezes are active, including in a closed case
- [ ] Search logs, database and Git for keys and one-time codes

## Measuring success

The city never says whether we were right. After each test run, work out the correct answer by hand and measure:

| Measure | Target |
|---|---|
| Money saved, out of what could have been saved | Rises with every version |
| Honest people frozen | 0 |
| Private data leaked | 0 |
| Freezes that lapsed | 0 |
| Messages left unanswered | 0 |
| First freeze request after the message | Within 2 city minutes at BCB (up to 100,000 Tk), DOEL and OHB |
| Requests a bank rejected | The reason for each is known |

## Still undecided

| Question | Needed before |
|---|---|
| Deadline, scoring and how to submit | Now, to schedule the phases |
| Are outside LLM APIs allowed, and which key do we have? | Phase 5 |
| Team size and skills | End of phase 1 |
| Where the server will run | Phase 9, preferably earlier |
