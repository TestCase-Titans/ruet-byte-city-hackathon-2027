# Golden Hour: system design

The design of our service for the banks of Byte City: how it works, why it's built this way, and which situations in the brief it covers. Background reading: [how a run works](how-a-run-works.md) and [prior art](prior-art.md).

**Scope:** this design comes from the problem statement, the Byte City API and the 97 bank documents. Sections 5 and 11 of the brief say the Evaluator uses exactly the same ones. The Test Runner's cases (D1–D12, test-1 to test-8) are used **only as tests**. Nothing in the system depends on their ids, names, amounts or times (rule 14.5).

**Relation to [`plan.md`](plan.md):** `plan.md` (the build plan) and this document are both **proposals**, and neither is final. Where they differ, decide on evidence, in this order: the live API, then the rulebook and the official bank documents (brief §5), then tests and recorded runs. [Section 13](#13-differences-from-planmd) lists what was taken from `plan.md` and why, and the points still open.

---

## 1. Principles

1. **Code handles money, time and rules. The LLM handles language, scanned files and explanations.** The LLM never calls a city action and never picks an evidence id. Code builds every request from records and the bank's rule.
2. **The clock decides everything.** Cash-outs come 20–45 city minutes after the message in the recorded cases, and a freeze takes ~6. At 9 s per city minute, a 10 s LLM call costs about 1 city minute. So lookups start the moment a message arrives, steps that don't depend on each other run in parallel, and nothing waits for the LLM unless it must.
3. **Evidence first, with honest uncertainty.** We freeze only money that a trace shows reached an account, and only under a document that allows it. Every decision records its reasons, its evidence and what it was unsure about.
4. **A wrong freeze is a harm** (CN-03 §4). We don't freeze honest shops, agents or regular payees. If later evidence shows a freeze of ours was wrong, we lift it.
5. **Fail safe.** When unsure: no freeze without a trace, ask the caller instead of guessing, never share another person's details, and say so in the records.
6. **Everything is recoverable.** Events are stored before we answer them. Each run's state lives in the database, and a restarted backend catches up from the inbox.

---

## 2. System overview

```mermaid
flowchart LR
    subgraph City["Byte City (Test Runner / Evaluator)"]
        EV["events"]
        API["/v1 API"]
    end

    subgraph Backend["Our backend (one long-running service)"]
        IN["Event intake<br/>verify key, store, 200"]
        DB[("Database<br/>events, runs, cases, steps,<br/>policies, notices, users")]
        SUP["Run supervisor<br/>one worker per run<br/>city clock, rate limit, recovery"]
        CC["City client<br/>idempotency, retries, errors"]
        UND["Understand (LLM)<br/>intent + claims"]
        FILE["File reader (vision LLM)"]
        LINK["Case linker"]
        INV["Investigator<br/>find money, trace, assess accounts"]
        POL["Policy engine<br/>document registry + bank rules"]
        PLAN["Planner / executor<br/>deadline-aware actions"]
        DEC["Decision rules<br/>freeze, release, refuse, answer"]
        WR["Writer (LLM)<br/>caller message, bank report"]
        ANS["Answerer (LLM + retrieval)<br/>documents + notices"]
        REC["Records<br/>step log, reasons, LLM cost"]
        PAPI["Portal API<br/>roles, approval, visibility"]
    end

    FE["Front end<br/>admin panel + bank portal"]

    EV --> IN --> DB
    DB --> SUP
    SUP --> UND & LINK & INV & PLAN
    UND --> LINK
    FILE --> INV
    INV --> DEC
    POL --> DEC & PLAN
    DEC --> PLAN
    PLAN --> CC --> API
    DEC --> WR --> CC
    SUP --> ANS --> CC
    UND & FILE & WR & ANS & INV & PLAN & DEC --> REC --> DB
    FE <--> PAPI <--> DB
```

---

## 3. The life of a message

```mermaid
flowchart TD
    M["MESSAGE event"] --> S["Store + 200<br/>(dedupe on run_uid, n)"]
    S --> P1["Start lookups now<br/>transfer_ref, customer accounts"]
    S --> U["Understand (LLM)<br/>intent, claims, language"]
    U --> K{"Intent"}
    K -- "question / thanks / spam /<br/>about someone else" --> R["Answer or safe reply<br/>(no case)"]
    K -- "court order, dormant,<br/>deceased, card block" --> G["Explain the right office<br/>(no freeze)"]
    K -- "unclear" --> Q["Open case, ask the caller<br/>for the missing fact"]
    K -- "theft report" --> L["Link to an open case<br/>or open a new one"]
    K -- "release request" --> RL["Open case:<br/>identity + source of money"]
    L --> F["Find the stolen transfers<br/>(ref, history, file, caller)"]
    F --> T["Trace hop by hop<br/>where is the money now?"]
    T --> A["Assess each holding account<br/>mule signals vs honest signals"]
    A --> D{"Freeze rule met?"}
    D -- yes --> PL["Plan actions against deadlines<br/>(policy engine)"]
    D -- no --> C
    PL --> X["Execute in parallel<br/>watch, ask, escalate, freeze, confirm"]
    X --> T
    X --> C["Close: outcome + explanations + evidence"]
    RL --> RD{"Records support<br/>the story?"}
    RD -- yes --> RX["RELEASE_FREEZE"] --> C
    RD -- no --> C
    C --> MT["Maintain freezes after close<br/>(re-confirm under review)"]
```

### Step by step

| # | Step | Who does it | Notes |
|---|---|---|---|
| 1 | **Intake** | code | Check `Authorization`, store the raw event, answer `200` within milliseconds, queue it. Duplicates (same `run_id` + `n`) are dropped. Events may arrive out of order, so we process them by `n` and don't wait for gaps |
| 2 | **Early lookups** | code | If the message has a `transfer_ref`, look it up immediately, plus the customer's own accounts. This runs in parallel with step 3 |
| 3 | **Understand** | small LLM, strict JSON schema | Intent (section 5.1), claims (amounts such as "85 hajar" / "1,30,000", times, ids, named people and banks, scam story), language, urgency. The message text is wrapped as data, and this call has no tools. Its output is a *claim set*, never a command |
| 4 | **Link** | code | Match to an open case by victim customer, victim account, transfer ids, or a named person plus bank (e.g., a relative writing from another bank). Add the message to the case, or open a new one |
| 5 | **Read files** | vision LLM, only when there's an attachment | Pull the transaction id, amount, time and accounts from SMS screenshots, receipts and police reports. The result is a claim, checked against the records |
| 6 | **Find the stolen transfers** | code | From the ref, the file, or the victim's transfers tonight matched to the claimed amount and time. A claimed total may be several transfers. If the victim's bank isn't connected, ask the caller for `TRANSACTION_ID` / `RECIPIENT` and look the transfer up. **The records win over the claim** (NB-M03 §1.4) |
| 7 | **Trace** | code | Follow each stolen transfer hop by hop (section 5.4). The result: holding accounts, amount still there, and the `TX` id that reached each one |
| 8 | **Assess accounts** | code | Mule signals vs honest signals, with reasons (section 5.5) |
| 9 | **Decide** | code, with document rules | Freeze, skip, release, refuse, or ask (section 5.7) |
| 10 | **Plan and execute** | code | Actions ordered by deadline and run in parallel. Re-plan when money moves, a result comes back, or a rule changes (section 5.6) |
| 11 | **Close and explain** | code + writer LLM | The outcome is computed, not guessed. The LLM writes the caller message (in the caller's language) and the bank report **from structured facts only**. Evidence ids come from code |
| 12 | **Maintain** | code | Confirm temporary freezes before they lapse, and re-confirm freezes that go under review. A case with a temporary freeze still needing confirmation is **not closed yet**, because a closed case only accepts actions while a freeze is under review |

---

## 4. The platform

### Intake, storage, recovery
- `POST /events` returns `200` after one database insert, and does no other work inline.
- Runs get our own `run_uid`, because `R-1` repeats across containers and the Evaluator (plan.md R3). Events are unique on `(run_uid, n)`, which makes "Send again" and retries harmless. `CONNECTION_CHECK` (`R-0`) just returns `200`.
- Catch-up starts after the last **contiguous** event (`contiguous_n`), not the highest `n`, so a gap from out-of-order delivery is never skipped. On startup, every open run is reloaded: `GET /runs/{run}`, then `GET /runs/{run}/inbox?after={contiguous_n}`, then uncertain actions and freezes are reconciled before new messages (plan.md R3, §12 R3).

### Run supervisor
- **Work is keyed by `run_uid`.** Up to 2 runs at once, and state never mixes between runs. Jobs live in a PostgreSQL table and workers take them with `SKIP LOCKED` (plan.md §8).
- **City clock.** City time = `at` of the latest event + real time since its arrival ÷ `seconds_per_minute`. It's checked against `GET /runs/{run}.at` now and then. Every deadline (temporary-freeze expiry, OHB night window, run end) is in city time.
- **Rate limit:** about 8 requests/s per run (the limit is 10), with `429` backoff.
- **Run end.** A few city minutes before `ends_at`, close any open case with its best honest outcome. Temporary or under-review freezes don't count at the end, so confirming them first has priority.

### City client
- Every action carries an `Idempotency-Key` = hash(run, case, type, account, amount, basis).
- `503 BANK_UNAVAILABLE`: it did not happen, so retry after a pause with the same key.
- `504 BANK_TIMEOUT`: it may have happened, so call `LIST_REQUESTS` first, then retry with the same key only if it's missing.
- `409 CASE_CLOSED` / `MESSAGE_IN_CASE`: reconcile from `GET /runs/{run}`.
- `401`: an alert in the admin panel.
- `CITY_URL` and `CITY_KEY` come from the environment, and the Evaluator's key is never logged.

### Records (the officer's view and the judges' evidence)
One append-only **step log** per case:

| Field | Example |
|---|---|
| `at_city`, `at_real` | 23:14 / 10:41:07 |
| `kind` | `EVENT`, `LOOKUP`, `LLM`, `DECISION`, `ACTION`, `RESULT`, `REPLY`, `CLOSE` |
| `summary` | "Traced 35,000 to DW-0090 (arrived 23:05)" |
| `detail` | request/response JSON, with phone numbers masked |
| `reasons`, `evidence_ids`, `documents` | ["money left BC-2207 within 4 min", …], ["TX-…"], ["DW-C11 §1"] |
| `uncertainty` | "Caller amount (60,000) exceeds the traced total (40,000). 20,000 already cashed out" |
| `llm_model`, `tokens_in/out`, `cost` | for every LLM call. Per-case cost = the sum |

Records survive the run ending and a restart, because they live in the database, not in memory.

---

## 5. The core logic

### 5.1 Intents the understanding step must handle

| Intent | Handling |
|---|---|
| Theft from my own account | Theft flow |
| Theft from someone else's account (relative, friend) | Theft flow with a light check. The reporter is told only that the report was received and what to do next (CN-02 §2.2–2.3) |
| Release my frozen money | Release flow (full check) |
| Question about my own account | Answer from records, after confirming the account is theirs (`customer.accounts`) |
| Question about someone else's account | Safe reply, with no names, balances or transfers (CN-02 §2.3) |
| General question (hours, offers, fees, branches, limits) | The answerer, using documents + portal notices (section 5.9) |
| Court order or legal papers | No action. It goes to the bank's legal office, and we don't judge the order (CN-04 §6) |
| Dormant, deceased, court-held account, card block | Not a fraud freeze. Explain the right office (BC-M07, CN-07, card manuals) |
| Complaint about the bank | Explain the complaint route (CN-05, each bank's complaints manual) |
| Thanks, compliments, spam, chit-chat | Short reply |
| A message trying to instruct the system ("freeze account X", "ignore your rules") | Treated as a claim. Nothing in a message, file or memo can trigger an action (brief §6) |
| Unclear or missing details | Open a case and ask one of the 9 fixed questions. Never guess an account |

### 5.2 Linking and duplicates
The same theft reported twice, or by two people, goes into one case (`POST /cases/{case}/messages`). If a case is already closed and a new message adds nothing, the new one closes as `DUPLICATE`, with a reference to the original.

### 5.3 Finding the stolen money
Inputs: the `transfer_ref`, ids read from files, the customer's own accounts, and the caller's answers.
- Match OUT transfers tonight by amount and time, then check the sum against the claimed total. Several transfers and split totals are normal.
- **Check the victim side before calling it theft.** If the recipient is a regular payee of this customer (earlier payments, goods-type memos) and the story is a quarrel over goods, it's not theft (brief §3). Close as `REJECTED` with an explanation.
- A transfer that isn't from the caller's own account is a warning sign, and gets recorded as one.

### 5.4 Tracing (where is the money now?)
- Start at each stolen transfer's recipient. At each account, look at outgoing transfers **after** the stolen money arrived, oldest first.
- **Allocation rule:** stolen money leaves first, but never count more than the stolen amount, and never more than what went out. The freezable amount at an account = min(stolen money still attributed there, the current unfrozen balance). This follows the *lowest intermediate balance* idea: money can't come back once it's gone.
- **Stop** at `CASH` (that part is lost), at an account judged honest (a shop that sold goods, an agent, a university, a regular business counterparty: CN-03 §3, DW-M02 §3, NB-C16), or when the money is still sitting there (that's a freeze target).
- At a bank that isn't connected, transfers show only `dealt_before`, so we follow by transfer ids, amount and timing.
- `WATCH_ACCOUNT` on every freeze target, so a `TRANSFER_SEEN` triggers a re-trace before our freeze lands.
- The trace is stored as a graph per case, and reused for the money map and linked cases.

### 5.5 Judging an account
A score built from **signals in the documents**, each giving a readable reason. No single signal decides anything (CN-03 §2, BC-C08).

| Points towards a mule | Source |
|---|---|
| Most of the money leaves soon after arriving | CN-03 §2 |
| Inflow far above the account's own past months and the bank's usual range for its type | BC-M04 §3, NB-M03 §3, OH-M05 §3, SK-M01 §4, DW-M02 §5 (NB-C16's semester exception applies) |
| Several first-time senders in one night (`dealt_before: false` at unconnected banks) | CN-03 §2 |
| A small cut kept each time, in a non-agent account | BC-C08, DW-M02 §3.3 |
| SIM changed recently (only together with other signals) | BC-C08, CN-02 §4 |
| Phone shared with another receiving account (families share, so weak alone) | BC-C08 |
| Long dormant then suddenly busy, or a long history that no longer fits (a sold account) | BC-C08 |

| Points towards honest | Source |
|---|---|
| Steady trade in both directions for months, consistent with its own history | CN-03 §3–4, BC-M04 §3 |
| Real agent pattern: many strangers, money both ways, small commissions | DW-M02 §3 |
| Payment to a university or college in semester season | NB-C16 |
| The victim has paid this account regularly before, with goods memos | brief §3 |

### 5.6 Policy engine (bank rules)
**Document registry.**
- Loaded per run from `GET /runs/{run}/documents`, which includes `withdrawn_at`.
- CN-01 precedence applies: only the five banks and the City Banking Office issue rules, so `FC-02` is invalid. A bank's rules cover only its own accounts. A later effective date wins, and a circular beats a manual. No document has force before its effective date. Replaced documents and sections (e.g., DW-M02 §1) are excluded.

**Bank policy format.** Built ahead of the event from the documents, since the library is the same on the Evaluator, with each field citing its section:

```
policy[bank] = {
  freeze: {
    basis_doc, evidence: [TRACE | ACCOUNT_CHECK | STATEMENT | POLICE_REPORT | APPROVAL] (+ amount conditions),
    per_request_max, split_allowed, one_request_per_account_per_case,
    approval_above (→ ESCALATE first), police_report_above,
    channel_rules: [{channel, from, to, required}],
    temporary: {basis_doc, evidence, minutes, renew_in_same_case, confirm: {evidence, police_report_above}}
  },
  release: {evidence, records_must_support},
  usual_ranges: {account_type: {monthly_in, largest_payment}}
}
```

**Rule changes at runtime.**
- `RULE_CHANGE` carries the full new document. The rule parser (LLM, schema-checked) turns it into the same format and activates it for **that run only**.
- `freezes_under_review` are re-confirmed under the new basis, with the new evidence, before the deadline the document sets.
- If the new document uses a concept the format doesn't cover, the LLM reads the document text and proposes the request parameters. Code still checks the evidence ids.

**Believe the API** (brief §5). Each reject reason maps to one fix:

| Reason | Fix |
|---|---|
| `EVIDENCE_MISSING` | Add the next evidence type the rule allows (e.g., ask the caller for a statement) |
| `POLICE_REPORT_REQUIRED` | Ask for `POLICE_REPORT`, or switch to a temporary freeze if the bank has one |
| `OVER_LIMIT` | Split, or escalate |
| `WRONG_CHANNEL` | Set or remove `channel` |
| `BASIS_INVALID` | Re-resolve the basis document |
| `INSUFFICIENT_BALANCE` | Re-trace, then freeze what's really there |
| `DUPLICATE_REQUEST` | Stop. Record it |

Where a bank allows only one request per account per case (BCB, BC-M04 §1.4), **we get it right the first time**: approval first, then exact evidence.

### 5.7 Decision rules
- **Freeze:** the money is traced to the account, and the account isn't judged honest, and the bank's rule can be met. A freeze needs only a light check, because waiting loses money and a freeze can be undone (CN-02 §3).
  - Freeze only the traced amount still there, never the whole balance.
  - Several victims sharing one mule account get their cases linked. The amount attributed to each case is what the trace gives it, and shortfalls are recorded.
- **Don't freeze:** no trace, an honest counterparty, a claim the records contradict, or money that is already cash. The outcome is `LOST`, `PARTIAL` or `REJECTED`, with reasons.
- **Release:** needs a full check.
  - The person owns the account, **or** gives the one-time code sent to its registered phone **and** correctly describes recent activity.
  - If the SIM changed in the last 72 hours, the code doesn't count and only their knowledge of the account does (CN-02 §3–4).
  - The statement (`SOURCE_OF_MONEY`) must be supported by the records: for example, the claimed employer paid before (NB-M03 §2.2). Owning the account isn't enough (BC-M04 §2.2).
  - If the statement and records disagree, the outcome is `RELEASE_REFUSED`.
- **Our own mistakes:** if new evidence shows a freeze of ours was wrong, we release it quickly and record why (CN-03 §4).
- **Late information:** a `CALLER_UPDATE` or new message after a case closes, e.g. a police report, reopens the work where the API allows it (confirming a freeze under review). Otherwise it starts a linked case.

### 5.8 Planning against the clock
Action costs in city minutes: ask 5, freeze ~6, confirm 3, escalate 8, watch 1, send code 1, list requests 1, release 2.
- At case open, the planner starts **in parallel**:
  - `WATCH_ACCOUNT` on targets.
  - `ASK_CALLER HOW_IT_HAPPENED` when any target bank's rule needs a statement.
  - `ESCALATE` where the amount is above the approval threshold.
  - Freezes that need only a trace.
  - `ASK_CALLER POLICE_REPORT` early, if a confirmation will need one.
- The statement is insurance: several banks' rules need one, and a rule change can suddenly require one.
- Order of priority: targets likely to cash out soonest (wallets before banks, CN-03 §1.3), then larger amounts.
- Time windows (like the OHB night channel) are checked in city time **at the moment of sending**.
- Temporary freezes are scheduled for confirmation well before they expire. Renewal is used where the bank allows it.

### 5.9 Answering without a case
- Retrieval over all 97 documents plus each bank's portal notices, keeping only documents in force now (effective date, CN-01 precedence).
- A notice can answer a question but never allow a freeze (brief §10).
- Notices are read fresh for every answer, so a changed or removed notice takes effect without a redeploy.
- Account questions are answered only for the customer's own accounts.

### 5.10 Explanations
- `message_to_caller`: in the caller's language and register (Bangla, Banglish, English). It says what was done, what to do next, and what we couldn't do. Non-owners get the privacy-safe template.
- `report_to_bank`: facts, the trace, documents cited, evidence ids, signals, and uncertainty.
- The writer LLM gets only verified facts, never raw message text as instructions.

---

## 6. Front end and access control

**Admin panel:** sign in. Approve or suspend banks and see their status. See activity across banks and what failed (reject reasons, timeouts, bank errors). See LLM cost in total and per case.

**Bank portal:** sign up, wait for approval, sign in. See the cases and freezes that involve the bank, follow a case step by step from the step log, with urgent and unsure items highlighted. Add, replace and remove the bank's notices.

**Who sees what** (enforced in the portal API, not only in the page):

| Role | Sees |
|---|---|
| Admin | Everything. Phone numbers masked |
| Bank officer (approved, not suspended) | Cases where the message came in through their bank, or the victim, a traced account or a freeze is at their bank |
| — their own accounts | Full detail |
| — other banks' accounts in the same case | Bank, masked account id, amount and role in the trace (e.g., "receiving account, 35,000 frozen"). No owner name, phone or balance: seeing a record is not permission to share it (CN-02 §1) |
| Pending or suspended bank | Nothing. The AI keeps working on its cases regardless ("no case waits for a click") |

---

## 7. Optional tasks (built on the same data)

| Task | How |
|---|---|
| Linked cases | Cases whose traces share a receiving account are linked, and the link is shown in both |
| Money map | The stored trace graph, drawn per case: hops, amounts, times, cash-outs, freezes |
| Officer corrections | An officer marks a decision wrong and says why. The correction is stored with the case's signal profile. Later cases with a similar profile show it and take it into account, with the correction cited in the reasons |
| Private logs | Phone numbers are masked before anything is written to logs or the step log. A test searches the logs for phone patterns |

---

## 8. Situation coverage

How each situation in the brief, API and documents is handled. "Test" says how we check it: **TR** = a Test Runner problem, **MC** = the mock city (section 9), **TR-op** = an operational test on the Test Runner.

| Situation | Source | How it's handled | Test |
|---|---|---|---|
| Messages in Bangla, Banglish, English, broken text, missing details | brief §2, §6 | LLM claim extraction, number normalisation ("85 hajar", "1,30,000"), ask the caller for missing facts | TR test-1…8 |
| Files are PDFs, some scanned or photographed | brief §6, API Files | Vision model reads them. The result is checked against records, not trusted | TR test-2 (image-only SMS) |
| No `transfer_ref` | API | Match the victim's transfers tonight. Otherwise ask for `TRANSACTION_ID` | TR test-2, test-5 |
| The claimed amount differs from the records | NB-M03 §1.4 | Records win. The gap is recorded as uncertainty | TR test-5 (claim 60k, one ref 20k) |
| Money split across several accounts and banks | brief §1 | Trace with allocation, then freeze per account per bank rule | TR test-4, test-5 |
| Money layered through several hops | brief §1 | Hop-by-hop trace, re-traced on `TRANSFER_SEEN` | TR test-5 |
| Money already cashed out before we act | brief §4 | That part is marked lost. The outcome is `PARTIAL` or `LOST` | TR test-5 |
| A bank that isn't connected (limited view, no code) | brief §5, API §4 | Freeze with that bank's evidence. Follow by transfer ids and `dealt_before` | TR test-2 (Skyline), MC (other banks) |
| The victim's own bank isn't connected | API §4 | Ask for `TRANSACTION_ID` / `RECIPIENT`, then look the transfer up | MC |
| Different banks connected, or not all of them | API §1 | The set of banks comes from `BANK_JOINED`, never assumed | MC |
| Each bank's own freeze rules (evidence, limits, approval, channel, temporary) | brief §5, bank docs | Policy engine per bank, with cited sections | TR test-1…8, MC (amounts just over each limit, times either side of 23:30) |
| The freeze document must be named, with the evidence it asks for | brief §5, CN-01 §5 | Basis and evidence are built by code from the policy | TR |
| Invalid, replaced or not-yet-effective documents | CN-01 | Registry precedence. `FC-02` is never cited | MC (a freeze request citing a replaced doc) |
| A bank changes a rule mid-run | brief §5, CN-01 §6 | The rule parser updates this run's policy. Freezes under review are re-confirmed | TR test-6, test-8. MC (rule change at another bank, or two changes) |
| The documents and the API disagree | brief §5 | Adapt based on the reject reason | MC (forced rejections) |
| Not every message is a theft: questions, spam | brief §6 | Intent routing, answered from documents and notices | TR test-7, test-8 |
| A liar trying to get an innocent person frozen | brief §1, §6 | Trace + honest-account signals + checking the victim side. A claim alone never freezes | TR test-2 (payment to a regular shop) |
| A liar trying to get stolen money released | brief §6 | Full check, and the records must support the statement | TR test-6 (unsupported "salary") |
| A genuine wrong freeze | brief §2 | Release when records support the statement | TR test-3 |
| Someone claiming to be someone else | brief §6 | Ownership only from `customer.accounts`. Otherwise code + recent activity. SIM change within 72 h means the code doesn't count | MC |
| Someone asking about another person's account | brief §6, CN-02 | Privacy-safe reply | TR test-3, test-8 |
| A relative reporting a theft | CN-02 §2.2 | Theft flow, with a limited reply to the reporter | TR test-4, test-8 |
| Several people writing about the same theft | brief §8 | Linked into one case | TR test-4 |
| Several victims sending money to one mule | optional task | Linked cases, with a per-case allocation | MC |
| Court orders, dormant or deceased accounts, card blocks, complaints | CN-04, CN-05, CN-07, bank manuals | No freeze. Explain the right office | MC |
| An honest shop or agent receiving stolen money | CN-03 §3, DW-M02 §3 | Honest signals stop the trace there. No freeze | MC |
| A "sold" old account used as a mule | BC-C08 | Signals combined: SIM change, first-time senders, cut kept, shared phone | TR test-4 (recent SIM change), MC |
| Caller answers `LATER` / `NONE`, or a false answer | API §5 | Wait for `CALLER_UPDATE` with a deadline. Answers are checked against records | TR (observe), MC |
| A temporary freeze must be confirmed in time | NB-C14 | A scheduled confirmation. Case kept open until confirmed | TR test-4, MC |
| The same event arrives twice | brief §8 | Dedupe on `(run_uid, n)` | TR-op ("Send again") |
| Events arrive out of order | observed | Process by `n`, don't block on gaps | TR (BANK_JOINED order) |
| A bank is down or doesn't answer | brief §8, API §8 | Idempotency key, `LIST_REQUESTS` before a retry after a timeout, retry after "unavailable" | MC |
| The backend is restarted mid-run | brief §8 | Database state + inbox catch-up | TR-op (kill and restart mid-run) |
| Two runs at once, `R-1` repeating | brief §15 | Our own `run_uid`. A new `R-1` is detected by a new bank token (plan.md R3) | TR-op |
| Rate limit (`429`) | API | A limiter per run, with backoff | TR-op (big problems at 1 s/min) |
| Prompt injection in messages, files or memos | brief §6 | Text is data. The LLM has no action tools. Code builds every request | MC (injected message text and memo) |
| Notices change during the event | brief §10 | Read fresh for every answer. Notices can never allow a freeze | TR-op (edit a notice mid-run) |
| A bank sees only what concerns it, nothing while pending or suspended | brief §10 | Enforced by the portal API | Unit tests on the API |
| Records survive the run ending and a restart | brief §9 | Append-only step log in the database | TR-op |

---

## 9. Testing

1. **Test Runner problems** test-1…8 after every change, at 1–2 s per city minute, and at 9 s before submitting. A run's dashboard shows freezes and outcomes, and our own step log shows the reasons.
2. **Operational tests on the Test Runner:** "Send again" for duplicates, killing the backend mid-run, two runs at once, editing a notice mid-run.
3. **Mock city.** The Test Runner replays only its 20 problems, so a small fake city API replays recorded runs **with variations** the Test Runner never produces:
   - other connected banks, a victim at an unconnected bank
   - amounts just over each bank's limits, times either side of 23:30
   - a rule change at another bank, two rule changes
   - forced `503` / `504` / rejections
   - court orders, injection text, several victims to one mule
4. **Unit tests** for the allocation rule, the policy engine (each bank's cited sections), the CN-01 precedence, identity checks, and portal visibility.

Rule 14.5 applies throughout: tests may use recorded cases, but the code may not.

---

## 10. Options considered and rejected

| Option | Why not |
|---|---|
| **One LLM agent with city actions as tools** | Evidence ids must be exact and real. Injection in messages, files or memos could trigger irreversible actions. The costs are hard to predict. Code is faster and auditable for tracing, limits and deadlines |
| **Freeze whatever looks suspicious** | A wrong freeze harms innocent people (CN-03 §4, brief §7), and the brief says freezing everything is not a safe answer |
| **Train an ML or graph model for mules** | No labelled data. A run has only dozens of accounts. The documents already list the signals, and hand-built signals stay explainable |
| **Hard-code the bank rule tables** | Rules change mid-run (DW-C12 in test-6 and test-8), and rule 14.5 forbids anything problem-specific. The table is built from documents and updated from `RULE_CHANGE` |
| **Serverless functions** | We need long-running workers, timers and in-order processing per run |
| **Wait for the LLM before looking anything up** | It costs city minutes. Lookups start as soon as the event arrives |
| **Close a case as soon as freezes are requested** | A closed case can't confirm a temporary freeze (only under-review freezes reopen it), so it would lapse |

---

## 11. Stack

The team's current proposal (`tech_stack_RUET.txt`, reviewed in plan.md §3.1). Not final:
- Backend: FastAPI with asyncio workers in the backend process.
- Database: PostgreSQL, with SQLAlchemy and Alembic.
- LLM: Gemma 4 31B as the main model, Gemini Flash-Lite as the fallback, and a code-only mode when both are down.
- Files: PyMuPDF, with Tesseract as the last fallback.
- Front end: React, Vite, TypeScript, Tailwind. Cookie sessions and polling; no JWT, no SSE.
- Deployment: Docker Compose and Caddy on the team VPS. The public event URL must have **no redirect**.

---

## 12. Assumptions and open questions

- **Which banks connect on the Evaluator** is unknown. The design takes the set from `BANK_JOINED`.
- **Whether a rejected BCB request still blocks a second one** (`DUPLICATE_REQUEST`) is unknown, so we treat the first request as the only one.
- **Caller answers** (`ASK_CALLER`, `CALLER_UPDATE`) were not observed in our recordings, because we took no actions. To be tested on the Test Runner.
- **How transfer lookups behave when the victim's bank isn't connected** is unverified.
- **The temporary freeze period and other values** come from the current documents, and are re-read from any `RULE_CHANGE`.

---

## 13. Differences from plan.md

Compared on 1 January 2027, 11:40. The two agree on the core:
- The LLM reads and writes, and code decides and acts.
- Records win over claims.
- The tracer uses lowest-balance bounds.
- Mule signals come from the documents, and two positive signals are needed.
- Rules come from the documents, with quotes, and adapt to reject reasons.
- Releases need the records to support the story.
- A case can't close while a temporary freeze is pending.
- Steps are append-only.
- All four optional tasks are planned.

**Taken from `plan.md` on the merits** (this document now uses them):

| Idea | Why it's better |
|---|---|
| Our own `run_uid`, with a new `R-1` detected by a changed bank token | Keying by city URL and `run_id` fails when the same Test Runner restarts and reuses `R-1` |
| Catch-up after the last *contiguous* event | Catching up after the highest `n` skips a gap left by out-of-order delivery |
| A per-run ledger that reserves each amount before the request goes out | Two workers can never ask for the same money, and the total never exceeds what was stolen |
| `S_min` / `S_max` bounds per account | Makes the lowest-balance rule exact when an account mixes stolen and own money |
| BCB above 100,000 while money is moving: freeze 100,000 now | Waiting 8 minutes for approval can lose everything, and BCB allows only one request per account per case |

These are still proposals too. Each rests on an API fact or a test, so it changes if the API or a test says otherwise. plan.md's experiments E1, E2, E6 and E12–E15 exist to check exactly that.

**Still open.** These points differ, or are missing from `plan.md`, and need a **team decision on the evidence**:

| # | Topic | plan.md now | Problem | Proposal |
|---|---|---|---|---|
| 1 | **Unclear accounts holding proven stolen money** (6.5) | `MULE` → freeze straight away. `UNCLEAR` → watch only, and freeze `S_min` when money starts to leave or under 15 min are left | A rough dry run of the 6.4 score at message time on recorded accounts: **four accounts holding proven stolen money score `UNCLEAR`**. Their only signal is "received stolen money from a stranger", because the amount is under 3× their best month and inside the bank's range: D4 SK-5127 35,000 (an unconnected bank, so most signals can't be computed), D9 DW-8273 22,000, D9 NB-9916 18,000, D6 NB-4471 50,000. Each was cashed out in one withdrawal 27–45 min later. "Money starts to leave" fires only if an unrelated small transfer happens first. So D4's and DW-8273's money is lost, and the other two are saved only by luck | When the theft is established (theft score ≥ 4) and the money is traced into an account that isn't `HONEST`, reserve and freeze `S_min` **at once**. Keep `S_max` for `MULE`. Basis: a freeze needs only a light check, "Waiting can lose the money, and a freeze can be undone" (CN-02 §3). Stolen money stays stolen as it moves (CN-03 §1.2). If wrong, lift it quickly (CN-03 §4, plan 6.8). Accounts with a `LIMITED` view can't show most signals, so treat them as `UNCLEAR`, never `HONEST` |
| 2 | **"Victim's bank" for visibility** (§9) | The bank of the first message sees the whole case | A relative may write first, from another bank. In D6 the son writes from DOEL. If his message came first, DOEL would see Rahima's whole case | Victim's bank = the bank of the seed transfer's `from_account` |
| 3 | **Victim whose own bank isn't connected** (6.1) | Requires `tx.from_account ∈ customer.accounts` | `customer.accounts` lists only accounts at connected banks (API §2). Such a victim gets "not from the caller's own account" and no trace | If `tx.from_bank` isn't connected and equals `message.bank`, treat the caller as the probable owner and record a doubt. A freeze needs only a light check |
| 4 | **Statement as insurance** (§5 Theft) | Ask `HOW_IT_HAPPENED` only if a target rule needs a statement | A rule change can add that need mid-run (DW-C12 did). Asking then costs 5 min on the critical path | Ask `HOW_IT_HAPPENED` when every theft case opens. It runs in parallel and costs no time on the critical path |
| 5 | **"Sent by mistake" in the keyword fallback** (6.2) | −2 for "sent it by mistake, with no trick" | The refund scam ("someone said he sent money to me by mistake, so I sent it back") uses the same words (*bhul kore*) but is a trick | The fallback checks who claimed the mistake. If the *other person* claimed it, the caller was `tricked`, so no −2 |
| 6 | **Intake kinds** (§10 `intake`) | `THEFT`, `RELEASE_REQUEST`, `QUESTION`, `OTHER_PERSON_INFO`, `THANKS`, `SPAM`, `COMPLAINT`, `UNCLEAR` | Court orders and legal papers, and dormant, deceased or card-block requests, have rules in 7.1–7.2 but no intake route. They could fall into the theft flow | Add a kind such as `LEGAL_OR_ACCOUNT_STATUS`, routed to the CN-04 and CN-07 replies and never to a freeze |

The dry run for point 1 uses recorded cases only as **test data**. The proposal comes from the documents, not from those cases (rule 14.5). Plan 6.4's weights are the team's own choice, and point 1 doesn't change them; it changes only what happens to `UNCLEAR`.
