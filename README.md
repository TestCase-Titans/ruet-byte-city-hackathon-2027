# Golden Hour

**An AI service that traces stolen money across banks and freezes it before it is cashed out.**

Byte City AI Hackathon, Mission 02 (Golden Hour) · RUET CSE Fest 2K27 · Team **TestCase-Titans**

| | |
|---|---|
| **Live product** | <https://ruet-hackathon.pabak.dev/> |
| **Event API** | `POST https://ruet-hackathon.pabak.dev/events` (needs the city's key) |
| **Health check** | <https://ruet-hackathon.pabak.dev/health> |
| **Design documents** | [System design](docs/architecture.md) · [Build plan](docs/plan.md) · [Prior art](docs/prior-art.md) |

### Sign in

Open <https://ruet-hackathon.pabak.dev/> and use one of these accounts. The passwords were made only for this event.

| Account | Email | Password |
|---|---|---|
| **Admin panel** | `admin@ruet-hackathon.pabak.dev` | `d7ddb276ca176ab4f6c38ae592ec56ddc4d19a067c920aab` |
| **Byte City Bank officer** | `bcb@ruet-hackathon.pabak.dev` | `26eab6ad2e4e180d31fa288bedf83581c1ebfb087d809c18` |
| **Neon Bank officer** | `neon@ruet-hackathon.pabak.dev` | `817b6cbb553ef206a1f145f776f23ace0582b2890338e037` |

![Money map of a theft case: the stolen 85,000 Tk traced through four banks and frozen in two accounts](docs/images/money-map.png)

*One theft, four banks. The customer lost 85,000 Tk. The service found it in two accounts at two other banks, froze all of it, and left the three accounts it judged honest alone.*

## Contents

1. [The problem](#the-problem)
2. [What we built](#what-we-built)
3. [How it works](#how-it-works)
4. [How it decides](#how-it-decides)
5. [Where the LLM is used, and where it is not](#where-the-llm-is-used-and-where-it-is-not)
6. [When things go wrong](#when-things-go-wrong)
7. [Security and privacy](#security-and-privacy)
8. [Results](#results)
9. [Known limits](#known-limits)
10. [Choices we made and rejected](#choices-we-made-and-rejected)
11. [Run it yourself](#run-it-yourself)
12. [Optional tasks and how to check them](#optional-tasks-and-how-to-check-them)
13. [Repository layout](#repository-layout)

## The problem

Stolen money moves between banks in minutes. Each bank sees only its own accounts and follows its own rules, so by the time one bank understands what happened, the money is at another bank or already withdrawn as cash. The time between the theft and the cash-out is the *golden hour*.

The same problem exists outside Byte City, and the systems that work share one idea: the banks act together, quickly.

- **India** runs a shared platform behind its 1930 helpline. It is reported to have saved more than 11,158 crore rupees across 32.8 lakh complaints by June 2026 ([Outlook Money](https://www.outlookmoney.com/retirement/cyber-fraud-rs-11158-crore-saved-across-328-million-complaints-how-to-report-financial-fraud-on-cybercrime-portal)).
- **The United States** runs the FBI's Financial Fraud Kill Chain, which contacts the receiving bank to ask for a freeze. Its 2025 snapshot shows about 507 million dollars frozen out of about 833 million lost ([IC3 brochure](https://www.ic3.gov/Outreach/Brochures/IC3-FFKC_Domestic.pdf)).
- **The United Kingdom** has made sending and receiving firms split the cost of refunding scam victims 50:50 since October 2024, so the receiving bank also has a reason to act ([Payment Systems Regulator](https://www.psr.org.uk/news-and-updates/latest-news/news/psr-confirms-new-requirements-for-app-fraud-reimbursement/)).

Our survey of these systems is in [docs/prior-art.md](docs/prior-art.md).

## What we built

One service that all five banks of Byte City can subscribe to. It sits between the customers and the banks and handles every message by itself.

| Part | What it does |
|---|---|
| **Autonomous case engine** | Reads a message in Bangla, Banglish or English, finds the stolen transfer, follows the money from bank to bank, and asks the right bank to freeze it under that bank's own rule |
| **Release handling** | Checks a request to unfreeze money against the records, and refuses it when they contradict the story |
| **Admin panel** | Approves and suspends banks, and shows activity across all banks, what failed, and the LLM cost in total and per case |
| **Bank portal** | Shows each bank its own cases step by step, with reasons, evidence and doubts, and lets it manage its own notices |
| **Permanent record** | Keeps every step, decision, document and doubt in PostgreSQL, where it survives the end of a run and a restart |

| Every step, with its reason, rule and evidence | Activity across all banks |
|---|---|
| ![Case page with the step-by-step timeline](docs/images/case-timeline.png) | ![Admin overview](docs/images/admin-overview.png) |

*The screenshots show local practice runs on the official Test Runner. All people, accounts and amounts are fictional.*

## How it works

```mermaid
flowchart LR
    City["Byte City<br/>events and bank API"]

    subgraph Service["Golden Hour backend"]
        IN["Event API<br/>check key, store, answer 200"]
        W["Worker<br/>events in order, catch-up"]
        E["Case engine<br/>trace, judge, act, close"]
        P["Policy gate<br/>bank rules and evidence"]
        L["Ledger<br/>never more than was stolen"]
        C["City client<br/>rate limit, retries"]
        PO["Portal API<br/>filters per bank"]
    end

    DB[("PostgreSQL")]
    LLM["LLM<br/>reads and writes text only"]
    UI["Admin panel and<br/>bank portal"]

    City -->|events| IN --> DB
    DB --> W --> E
    E --> P --> L --> C -->|lookups and actions| City
    E <-.->|text only| LLM
    E -->|steps, doubts, evidence| DB
    DB --> PO --> UI
```

1. **Store first.** `POST /events` checks the key, stores the event once and answers `200`. It makes no outgoing call, so a slow bank or LLM never delays the answer.
2. **Work from the database.** A worker handles each run's events in order and fetches any it missed from the city's inbox.
3. **Move each case forward.** The engine is a loop that is safe to repeat: look at the case as it is now, do the next useful thing, save, repeat. An event only updates the state and wakes the loop.
4. **Show the work.** The portal reads the same records the engine writes, so an officer sees what really happened.

### One theft, from message to frozen money

```mermaid
sequenceDiagram
    autonumber
    participant V as Customer
    participant G as Golden Hour
    participant A as Victim's bank
    participant B as Receiving bank

    V->>G: "My money is gone"
    G->>A: Look up the transfer and the accounts
    A-->>G: Records, used as evidence
    G->>G: Trace the money and judge each account
    G->>V: Ask only for what the bank's rule needs
    G->>B: Watch the account and request a freeze with evidence
    B-->>G: Accepted, temporary or permanent
    Note over G,B: A temporary freeze is renewed or confirmed before it ends
    G->>V: Explain what was saved and what was not
    G->>A: Close the case with reasons and evidence
```

## How it decides

Records decide. What a customer writes only tells the service where to look.

**1. Is it a theft?** Each fact from the records or the message adds or removes points:

| Fact | Points |
|---|---|
| The account owner reports a theft or a trick (someone else reporting: +2) | +3 |
| First payment ever to this receiver | +2 |
| The receiver's account shows signs of a mule | +2 |
| The victim has paid this receiver at least twice before | -4 |
| The story is about goods or a purchase | -3 |
| The customer says it was their own mistake | -2 |

A score of 4 or more establishes the theft. A case that freezes nothing and stays below 4 closes as `REJECTED`, never as `LOST`.

**2. Where is the money now?** Stolen money mixes with the account holder's own money, so a single exact number would be false precision. For each account the tracer computes two bounds: the least and the most stolen money it can still hold (the *lowest intermediate balance* idea from forensic accounting).

**3. Is the account a mule or an honest person?** Signals such as money leaving within 15 minutes, a jump over the account's own history, many first-time senders or a small cut kept each time count against it. Regular trade and earlier dealings count for it. A `MULE` verdict needs at least two signals from the account's records. The caller's accusation alone is never enough.

| Verdict | What the service may freeze |
|---|---|
| `MULE` | Up to the most stolen money the account can hold |
| `UNCLEAR` | Only the part that must be stolen, and only if the money is moving or the records show another signal |
| `HONEST` | Nothing |

**4. What does the bank's rule allow?** Each bank wants different proof. The rules are data, each with its source document, in [`rules_table.json`](backend/app/policy/rules_table.json):

| Bank | What a freeze needs |
|---|---|
| **Byte City Bank** | A trace. Above 100,000 Tk, also an approval. One request per account and case |
| **Doel Wallet** | A trace. Up to 50,000 Tk per request; more is split |
| **Neon Bank** | A trace up to 25,000 Tk, plus a police report above that. A temporary freeze needs a trace and the caller's statement |
| **Old Harbour Bank** | A trace and an account check. From 23:30 to 06:00 the request goes through the night channel |
| **Skyline Bank** | A trace and the caller's statement |

**5. Is it still within what was stolen?** The ledger reserves the amount under a database lock before any request leaves. All holds for one theft together are capped at the amount stolen.

## Where the LLM is used, and where it is not

Code decides and acts. The LLM only reads and writes text, and it cannot call a bank.

| Task | Who does it |
|---|---|
| Understand a message | Keyword rules first. The LLM only when they cannot tell |
| Read a police report or receipt | The PDF's own text first. The LLM only for scans |
| Answer a customer's question | The LLM, from the bank's documents and live notices |
| Trace money, judge accounts, choose a rule, set an amount, freeze, release, close | Code only |

- **Models:** Groq serves GPT-OSS 20B first, with GPT-OSS 120B as the text fallback and Qwen 3.8 27B for scanned files. The service keeps working with its code fallback when an LLM is unavailable.
- **Cost:** every call stores its tokens and an estimated price, shown per case and in total. The estimate uses a paid list price even when the free tier is used.
- **Prompt injection:** customer text and files reach the model as data, and every answer must match a JSON schema. Text that says "freeze this account" still cannot cause a freeze, because a freeze needs a recorded transfer.

## When things go wrong

| Failure | What the service does |
|---|---|
| The same event arrives twice | It is stored once per run and number, so the copy changes nothing |
| Events arrive late or out of order | They are handled in order, and missing ones are fetched from the inbox |
| The backend restarts | Work is stored in PostgreSQL. It reloads open runs and catches up by itself |
| A bank is down (`503`) | The request did not happen, so it is sent again after a pause |
| A bank times out (`504`) | It may have happened, so the service first asks the bank for its list of requests, and never blindly repeats a freeze |
| Money moves during a case | Watched accounts report it, and the trace runs again |
| A temporary freeze is about to end | It is renewed or confirmed with the evidence held so far |
| A bank replaces a rule during a run | The old document stops counting in that run, and its freezes are confirmed again under the new one |
| The LLM is slow or down | That model is skipped for three minutes, and the next option is used |

## Security and privacy

- **Each bank sees only what concerns it, enforced on the server.** The victim's bank sees the whole case. Another bank sees only its own accounts, and other banks' accounts appear as "an account at that bank".
- **Approval on every request.** A bank sees nothing before approval, and a suspended bank loses access on its next request. Suspension closes the portal only; the service keeps protecting customers.
- **Sign-in.** Passwords are hashed with scrypt. Sessions live on the server behind an HttpOnly cookie and can be revoked at once.
- **Personal data.** Phone numbers and keys are masked before anything is logged. Phones, ids and the sender's name are also masked before text goes to the LLM.
- **Careful replies.** Someone asking about another person's account gets no name, balance or transfer. A refused release never says which check failed, because that would teach a fraudster.
- **Secrets** live only in `.env` on the server and are never committed.

## Results

Measured on 1 January 2027 on the official Test Runner, problem `test-8` (one of its two full problems), at 1 real second per city minute, with **no LLM key set**, so these are code-only decisions:

| Cases | Result |
|---|---|
| Thefts | 5 of 5 handled: 2 recovered in full, 3 in part |
| Money | 291,479 of 355,000 Tk frozen permanently (82%) |
| Requests to release money | 3 of 3 refused, because the records contradicted the story |
| Questions and other messages | 4 of 4 answered, and no case opened |

Checks on the same code: 59 automated backend tests pass, `ruff` reports no problem, and the frontend builds.

These are practice problems. The amount that could still be saved depends on how fast the thieves withdraw it, so read the 82% as one run's result and not as a promise.

## Known limits

- **A theft report that also asks for a freeze can be misread.** In the keyword step, a sentence such as "my money is gone, freeze that account" may be taken as a request to release money. This is our most important known bug.
- **A lower limit announced during a run is not read.** When a bank replaces a rule, the service switches to the new document but keeps the old amount limit, so a large request can be rejected.
- **Bank rules were turned into data by people.** A rule with a completely new structure needs a person to add it.
- **Weights and thresholds are our judgement,** based on the bank documents and not learned from labelled data.
- **Scanned pages cannot be masked** before the LLM reads them.
- **One backend process does the work.** The city starts at most two runs at once. Serving many cities would need several workers.

## Choices we made and rejected

| We chose | Instead of | Because |
|---|---|---|
| Code decides, LLM reads and writes | An autonomous LLM agent that calls the banks | A wrong freeze locks an honest person's money. Each decision must be repeatable and explainable |
| A range of stolen money per account | One exact figure | Mixed money has no single true answer. The range shows how sure we are |
| A scoring model with named signals | A trained fraud model | There is no labelled data, and an officer can read and challenge a signal |
| PostgreSQL for data and the job queue | Redis or a message broker | One system to run and back up, with cases and jobs saved in the same transaction |
| A repeatable loop per case | One fixed sequence of steps | Money moves and rules change in the middle of a case |
| Server-side sessions | JWT | A suspended bank must lose access at once |

**Stack:** Python 3.12, FastAPI, SQLAlchemy, PostgreSQL 16 · React 18, TypeScript, Vite, Tailwind CSS, TanStack Query · Docker Compose, Caddy (HTTPS)

## Run it yourself

You need Docker, Python 3.12 with [uv](https://docs.astral.sh/uv/), and Node.js 22.

1. Start the city, open <http://localhost:12027>, and register a team with the event URL `http://host.docker.internal:8000/events`:

   ```bash
   docker run --rm -p 127.0.0.1:12027:12027 --add-host=host.docker.internal:host-gateway naim145/byte-city-test-runner
   ```

2. Copy `.env.example` to `.env`. Set `CITY_KEY` to the key from the dashboard, and choose an email and password for the admin and the two officers. `GROQ_API_KEY` is optional.

3. Start the database and the backend (PowerShell; on macOS or Linux use `.venv/bin/python`):

   ```powershell
   docker compose up -d db
   cd backend
   python -m uv sync
   .venv\Scripts\python -m alembic upgrade head
   python -m uv run --env-file ../.env python -m app.seed_users
   .venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```

4. Start the website in a second terminal, then open the address it prints:

   ```bash
   cd frontend
   npm ci
   npm run dev
   ```

5. In the city's dashboard, press "Check connection" and start `test-1`.

Run the tests with `.venv\Scripts\python -m pytest -q` in `backend/`. To put it on a server, and to stop or restart it, follow [deploy/README.md](deploy/README.md).

## Optional tasks and how to check them

| Task | How to check |
|---|---|
| **Linked cases** | Open a case whose stolen money reached an account that another case's money also reached. The case list shows a link badge, and the case page has a **Linked cases** tab naming the shared accounts. An officer sees a link only through accounts at their own bank |
| **Money map** | The **Money map** tab of a case draws the traced accounts bank by bank, with what each holds and what was frozen |
| **Private logs** | `scripts/check-private-logs.sh` on the server searches the backend and proxy logs and the step, LLM-call and doubt tables for phone numbers. `PASS` means none were found |
| **Officer corrections** | On a theft case, open **Corrections**, choose an account, say it is or is not a mule, and give a reason. The case records a `CORRECTION` step. In a later case, a similar account (same bank, same account type, most signals shared) whose verdict is `UNCLEAR` follows the correction, and its timeline shows "Correction applied". A clear `MULE` or `HONEST` verdict is never overridden: the step says the correction was "noted" but "not applied". A correction never creates a freeze basis or raises an amount |

**What the LLM sees:** phones, keys, transfer ids (`TX_1`), account ids (`ACC_1`), customer ids (`CUST_1`) and the sender's own name (`PERSON_1`) are replaced before any text goes to the LLM, and the answer gets the real values back ([`client.py`](backend/app/llm/client.py), `pytest tests/test_llm_masking.py`). Names of other people, such as a relative the sender mentions, are kept, because a relative's message is linked to the owner's case by name. A PDF whose text holds a transfer id or an amount is read by code and never reaches the LLM. Any other PDF has its first 2 pages sent as images, which cannot be masked.

## Repository layout

| Path | What it is |
|---|---|
| [`backend/`](backend/) | Event API, case engine and portal API |
| [`frontend/`](frontend/) | Admin panel and bank portal |
| [`deploy/`](deploy/) | Server deployment: Docker Compose, Caddy, instructions |
| [`docs/`](docs/) | Design, plan, prior art, rulebook and bank documents |
| [`custom_tester/`](custom_tester/) | Our own local practice simulator |
| [`scripts/`](scripts/) | Server start, checks and key setup |

Inside `backend/app/`, each folder has one job: `events` (intake), `runs` (clock and identity), `jobs` (worker and queue), `city` (bank API client), `cases` (engine), `tracing` (money and scores), `policy` (bank rules), `ledger` (amounts), `llm`, `guard` (masking), `audit` (steps) and `portal`.

## Team

**TestCase-Titans:** Adnan Mitul, Md. Iftekhar Zawad, Pabak Dev, Shovon

*Built for RUET CSE Fest 2K27. All people, banks, accounts and messages in Byte City are fictional.*
