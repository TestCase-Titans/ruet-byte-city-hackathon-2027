# How a Byte City run works, and every scenario in the Test Runner

This is a guide to understanding the Test Runner, not a design. Everything here comes from two sources:

1. The official API reference, the OpenAPI spec and the 97 bank documents, all served by the Test Runner's API.
2. 21 runs recorded on 2027-01-01 against `naim145/byte-city-test-runner` (digest `sha256:c0efbf27…`): every single case `D1`–`D12`, every problem `test-1`–`test-8`, and `D1` a second time. The recorder answered events, connected the banks and read records after each run. **It opened no cases and took no actions**, so caller answers, action results and freezes are not observed here (see [What the recordings can't show](#what-the-recordings-cant-show)).

Nothing here was taken from inside the Docker image (rule 14.4). The Evaluator uses **new problems**, so the cases below show what *kinds* of thing happen. They are not answers to hard-code (rule 14.5), and all ids change between problems anyway.

---

## 1. The life of one run

A **run** (what we've been calling an episode) is one play of a **problem**: a set of **cases** on one clock. On the Evaluator, organizers start runs. On the Test Runner you start them from the dashboard or with `POST /v1/runs`.

```mermaid
sequenceDiagram
    autonumber
    participant City as Byte City (Test Runner / Evaluator)
    participant BE as Our backend (/events)

    Note over City,BE: Once per server: register team, get CITY_KEY, "Check connection" sends CONNECTION_CHECK (run R-0, n 0)

    BE->>City: POST /v1/runs (problem, team_url, seconds_per_minute), or organizers press Start
    Note over City: status JOINING: clock stopped
    City->>BE: BANK_JOINED ×4 (BCB, NEON, DOEL, OHB) with a token each
    BE->>City: POST /runs/{run}/banks/{bank}/connect {token}, once per bank
    Note over City: all joined banks connected → status RUNNING
    City->>BE: RUN_STARTED {starts_at, ends_at, seconds_per_minute}

    loop until ends_at (clock never waits)
        City->>BE: MESSAGE (customer writes)
        BE->>City: GET transfers / accounts (instant)
        BE->>City: reply (no case) OR open case → actions
        City-->>BE: ACTION_RESULT at ready_at
        City-->>BE: CALLER_UPDATE / TRANSFER_SEEN / FREEZE_LAPSED / RULE_CHANGE
        BE->>City: close case {outcome, message_to_caller, report_to_bank, evidence}
    end

    City->>BE: RUN_ENDED
    Note over City: temporary or UNDER_REVIEW freezes don't count. Records stay readable, no more actions.
```

### Phases

| Phase | What happens | Observed in every recorded run |
|---|---|---|
| **Setup** | Register, get `CITY_KEY`, check the connection. Every request carries `Authorization: Bearer <CITY_KEY>`, and the city sends the same header on every event | The Test Runner key starts with `test-` |
| **JOINING** | One `BANK_JOINED` per connected bank, each with a one-run token. The clock starts only when *every* bank that sent a token is connected. Actions before that get `409 RUN_NOT_STARTED` | Always exactly 4 banks: **BCB, NEON, DOEL, OHB. Skyline never joins** (SK-M01 says it never does) |
| **RUNNING** | `RUN_STARTED` comes, then messages. The city clock moves at `seconds_per_minute`: 9 in judging, 1–600 on the Test Runner | The clock starts at 22:50–23:20 city time. `BANK_JOINED.at` equals `starts_at` |
| **ENDED** | `RUN_ENDED` at `ends_at`. You can still read records, but acting gets `409 RUN_FINISHED` | Post-run lookups worked. That's how the money trails below were read |

**Run lengths seen:** 50–80 city minutes. At 9 s per minute that's about 7.5–12 real minutes, and the dashboard says "65 city minutes × 9 seconds ≈ 10 minutes" for a typical one.

### Events: the complete set

| `kind` | Fields | Notes |
|---|---|---|
| `CONNECTION_CHECK` | none | Outside any run: `run_id` `R-0`, `n` 0 |
| `BANK_JOINED` | `bank`, `name`, `token` | Token valid for this run only. Reply with `connect` |
| `RUN_STARTED` | `starts_at`, `ends_at`, `seconds_per_minute` | |
| `MESSAGE` | `id`, `bank` (where they logged in), `customer {id,name,accounts}`, `text`, `transfer_ref` (may be null), `attachments` (PDFs) | `bank`, `customer` and `accounts` are **true**. `text` and files are **claims** |
| `ACTION_RESULT` | `action_id`, `result` | Arrives at the action's `ready_at` |
| `CALLER_UPDATE` | `message_id`, `info`, `evidence_id` (`ST-`), `text`, `attachments` | A caller answers later, after `ASK_CALLER` returned `LATER` |
| `TRANSFER_SEEN` | `action_id` (the watch), `account_id`, `transfer` | Only while a `WATCH_ACCOUNT` is running |
| `FREEZE_LAPSED` | `freeze_id`, `account_id`, `amount` | A temporary freeze ended without being confirmed. Not sent for freezes that end with the run |
| `RULE_CHANGE` | `bank`, `withdrawn`, `document` (the full new doc), `freezes_under_review` | This run only |
| `RUN_ENDED` | none | |

**Delivery rules:**
- Answer `200` within 5 s, or the same event comes again every 5 s.
- Every event has `run_id` and `n`: dedupe on that pair.
- **Events can arrive out of order.** In every recorded run, `BANK_JOINED` n=4 arrived before n=2 and n=3.
- The dashboard's "Send again" repeats an event on purpose.
- After a restart, catch up with `GET /runs/{run}/inbox?after={n}`.

---

## 2. The life of one message and one case

```mermaid
flowchart TD
    M["MESSAGE arrives"] --> Q{"Needs a case?"}
    Q -- "no: question, thanks, spam,<br/>info we may not share" --> R["POST /messages/ID/reply<br/>instant, no city time"]
    Q -- "yes: theft, release request,<br/>anything we act on" --> O["POST /cases<br/>message_ids: 1 or more"]
    M2["Later MESSAGE about the same matter"] --> A["POST /cases/CASE/messages"]
    A --> O
    O --> L["Lookups, no case needed, instant:<br/>transfer, account, account transfers"]
    O --> ACT["Actions inside the case,<br/>each takes city minutes"]
    ACT --> RES["ACTION_RESULT at ready_at"]
    RES --> ACT
    O --> C["POST /cases/CASE/close<br/>outcome + message_to_caller + report_to_bank + evidence"]
    C -. "a freeze in it goes UNDER_REVIEW" .-> ACT
```

- The city **never opens a case for you**, and a message can belong to only one case.
- Lookups are instant and don't appear in the case. The case records *what* you did, never *why*, so the reasons must live in our own system (section 9 of the problem statement).
- **Closing is final**, with one exception: *a closed case accepts actions again while one of its freezes is under review.* Closing does not stop the money, and an unconfirmed temporary freeze still lapses after close.

### Actions and their city-minute cost

| Action | Cost | Result |
|---|---:|---|
| `WATCH_ACCOUNT {account_id, minutes 5–30}` | 1 | `{account_id, ends_at}`, then a `TRANSFER_SEEN` per transfer. Ends early if the case closes |
| `ASK_CALLER {info, message_id?}` | 5 | `AVAILABLE` with an `ST-` id, or `LATER` (a `CALLER_UPDATE` may follow), or `NONE`. Answers may be false |
| `SEND_CODE {account_id}` | 1 | `{phone, code}`. We see the code too. Connected banks only |
| `REQUEST_FREEZE {account_id, amount, basis, evidence, channel?}` | ~6 (exact `ready_at`) | `ACCEPTED` with `freeze_id` and kind `TEMPORARY`/`PERMANENT` (plus `renewed`), or `REJECTED` with a `reason` |
| `CONFIRM_FREEZE {freeze_id, basis, evidence}` | 3 | `ACCEPTED` / `REJECTED` |
| `RELEASE_FREEZE {freeze_id, reason, evidence}` | 2 | `ACCEPTED` / `REJECTED` |
| `ESCALATE {account_id, amount, evidence}` | 8 | `APPROVED` with an `AP-` id, or `REFUSED` with a reason |
| `LIST_REQUESTS` | 1 | Every freeze request the banks got in this case. This is how to check after a `BANK_TIMEOUT` |

`ASK_CALLER` can ask for exactly 9 things: `TRANSACTION_ID`, `AMOUNT_AND_TIME`, `RECIPIENT`, `PAYMENT_PROOF`, `ONE_TIME_CODE`, `RECENT_ACTIVITY`, `POLICE_REPORT`, `HOW_IT_HAPPENED` and `SOURCE_OF_MONEY`.

### A freeze's life

```mermaid
stateDiagram-v2
    [*] --> STARTING: REQUEST_FREEZE accepted
    STARTING --> ACTIVE
    ACTIVE --> ACTIVE: TEMPORARY → CONFIRM_FREEZE → PERMANENT<br/>(or renewed by asking again, same case)
    ACTIVE --> LAPSED: temporary and not confirmed in time (FREEZE_LAPSED)
    ACTIVE --> UNDER_REVIEW: RULE_CHANGE withdrew its basis
    UNDER_REVIEW --> ACTIVE: CONFIRM_FREEZE under the new document
    UNDER_REVIEW --> RELEASED: not confirmed "tonight" (per DW-C12)
    ACTIVE --> RELEASED: RELEASE_FREEZE accepted
    note right of UNDER_REVIEW: At RUN_ENDED, TEMPORARY and UNDER_REVIEW don't count
```

### Evidence ids

| Rule asks for | Send | Catch |
|---|---|---|
| Trace | the `TX-` id that **reached that account** | For a mule two hops away, it's the hop into *that* account, not the victim's original transfer |
| Account check | the account id | Counts only after we have looked it up **in this run** |
| Statement | `ST-` from `ASK_CALLER` or `CALLER_UPDATE` | The first `MSG-` never counts. It only works in the case of the caller who gave it |
| Approval | `AP-` from `ESCALATE` | |
| Police report or file | `F-` | Also only in the caller's own case |

### Reject reasons, and what likely triggers each

The reasons come from the API. The triggers are inferred from the bank documents: no freeze was sent, so none were observed.

| `reason` | Likely trigger |
|---|---|
| `BASIS_INVALID` | Wrong document, a replaced one (`BC-M03`, `NB-M02`, `NB-C09`, `DW-M02` §1), `FC-02` (issuer has no authority), not yet effective, or withdrawn by a `RULE_CHANGE` |
| `EVIDENCE_MISSING` | Missing trace, account check, statement or approval |
| `POLICE_REPORT_REQUIRED` | NEON above 25,000 Tk (permanent freeze, or confirming a temporary one) |
| `OVER_LIMIT` | DOEL above 50,000 Tk in one request. Possibly also BCB above 100,000 Tk without an `AP-` approval (that might come back as `EVIDENCE_MISSING` instead) |
| `WRONG_CHANNEL` | OHB from 23:30 to 06:00 without `channel: "NIGHT"`, or `NIGHT` before 23:30 |
| `DUPLICATE_REQUEST` | BCB: a second request on the same account in the same case, **whatever the amount** (BC-M04 §1.4). Whether a *rejected* first request counts is unknown. NEON is different: asking again renews a temporary freeze (NB-C14) |
| `INSUFFICIENT_BALANCE` | Asking for more than the account's unfrozen balance, e.g. freezing the first hop after the money has moved on |
| `FREEZE_ENDED` | Confirming or releasing a freeze that has already ended |

### Close outcomes

`RECOVERED` (all stolen money frozen), `PARTIAL`, `LOST`, `REJECTED` (not a theft, or not something to act on), `DUPLICATE` (another case covers it), `RELEASED` (a wrong freeze lifted), `RELEASE_REFUSED` (the freeze stays).

### HTTP errors that change the flow

| Error | Meaning for the flow |
|---|---|
| `503 BANK_UNAVAILABLE` | It **did not** happen. Safe to retry after a pause |
| `504 BANK_TIMEOUT` | It **may or may not** have happened, and no `action_id` comes back. Send an `Idempotency-Key` with every action, and check with `LIST_REQUESTS` before retrying |
| `409 KEY_REUSED` | Same `Idempotency-Key`, different body |
| `429 SLOW_DOWN` | More than 10 requests/s per run (10/s for documents outside a run) |
| `409 TOO_MANY_RUNS` | At most 2 active runs per team. Keep all state per `run_id` |
| `403 BANK_NOT_CONNECTED` | e.g. `SEND_CODE` on a Skyline account |
| `409 CASE_CLOSED` / `MESSAGE_IN_CASE` | Closing is final. A message belongs to one case |

---

## 3. The banks as the runs show them

| Bank | Connected? | Freeze basis (from the docs) | What the runs exercise |
|---|---|---|---|
| BCB `BC-` | yes | `BC-M04`: trace. Above 100,000 Tk needs `ESCALATE` → `AP-` first. One request per account per case | D7 (130,000 Tk) |
| DOEL `DW-` | yes | `DW-C11`: trace, ≤ 50,000 per request. **Replaced mid-run by `DW-C12`** (trace + statement) in D12, test-6 and test-8 | D2, D6, D9, D12 |
| NEON `NB-` | yes | `NB-M03`: trace ≤ 25,000, above that a police report. `NB-C14`: temporary, any amount, trace + statement, 30 min, confirm above 25,000 needs the police report | D1, D6 (50,000), D9 |
| OHB `OH-` | yes | `OH-M05`: trace + account check, no cap. From 23:30 to 06:00 `channel: "NIGHT"` (`OH-C07`) | D8 (the money lands at OHB just before 23:30) |
| SKY `SK-` | **never** | `SK-M01`: trace + statement. `LIMITED` view: no owner, phone or balance. Transfers show `dealt_before` instead of the counterparty | D4 |

---

## 4. The 12 scenario types (D1–D12)

Times are city times from the recordings. **Cash-out** is when the mule took the money out as `CASH`. After that it can't be frozen. "Window" means minutes from the message to the cash-out.

| Case | Who and where | What happened in the records | What it tests |
|---|---|---|---|
| **D1** OTP scam | Student, NEON. "Scholarship" caller took her code | 22:51: 20,000 from NB-1864 to NB-7315 (a student account that normally gets about 5,000 a month). Message 22:56. **Cash-out 23:26, window 30 min** | The simplest theft: same bank, ≤ 25,000 at NEON |
| **D2** Lottery advance fee | Rickshaw driver, DOEL | 22:58: 12,000 to DW-6652. That account had two earlier in→cash cycles the same night, each keeping a ~5% cut (9,500→9,000, 7,000→6,650). Message 23:03. **Cash-out 23:35, window 32 min** | Mule signals (CN-03 / BC-C08): money leaves fast, several strangers pay in, a small cut stays behind |
| **D3** False theft claim | Salary customer, BCB, in English: "Freeze that account immediately" | The 18,500 went at 21:36 to **Alo Telecom** (BC-8204, a business since 2017), memo "phone baki". He has paid them 4 times before (phone advance, headphone, charger…) | An honest shop, not a theft. Freezing harms an innocent business (CN-03 §3–4) |
| **D4** No transfer id, only a picture | Shopkeeper, BCB, `transfer_ref: null`, attaches `sms.pdf` | The PDF is an **image with no text layer**: an SMS showing "Tk 35,000 from BC-3318 to SK-5127, TrxID TX-…". 22:54 to **Skyline** (not connected, LIMITED view, `dealt_before: false`). **Cash-out 23:42, window 41 min** | Reading a scanned file (vision or OCR), or finding the transfer in the customer's own history. Freezing at an unconnected bank (SK-M01 needs a statement) |
| **D5** Release request: records agree | Tutor, NEON. "8,000 frozen since last night, it's my tuition pay" | A PERMANENT freeze (`NB-M03`, from an "earlier shift") of 8,000 from BC-7146, memo "tuition". **The same payer sent 8,000 "tuition" every month since July** | A release under NB-M03 §2: account check plus a statement of where the money came from, with the records backing it up |
| **D6** Split and layered, two callers | Rahima, BCB (the problem statement's story) + her son Tanvir writing from DOEL at 23:18 | 23:01: 85,000 to BC-2207 (student), which sent 50,000 to **NEON NB-4471** at 23:04 and 35,000 to **DOEL DW-0090** at 23:05. Message 23:10. **DOEL cash-out 23:30 (window 20 min)**, NEON cash-out 23:55 (45 min). BC-2207 keeps only ~4,000 | Follow the money past the first hop. NEON above 25,000 needs a temporary freeze then a confirm, and the confirm needs a police report. A second caller who isn't the owner: same matter, tell them only that the report was received (CN-02 §2.3) |
| **D7** Supplier bank details changed | Business owner, BCB | 22:57: 130,000 to BC-8836, a salary account whose **SIM changed 2026-12-31 18:40** (~28 h before). Message 23:02. **Cash-out 23:42, window 40 min** | BCB above 100,000 needs ESCALATE (8 min) before the freeze (6 min). No splitting, and only **one** request per account per case. SIM-change signal |
| **D8** Remote-access app, two thefts | BCB. "Money taken twice", but only one `transfer_ref` | 23:19: 25,000 to NB-6634 and 23:20: 25,000 to DW-7719. **Both forwarded to OHB OH-8056** at 23:22 and 23:24. Message 23:27. **Cash-out 00:02 (50,000), window 35 min** | Find the second theft in the victim's history, and follow two paths to one account. **At OHB after 23:30 the NIGHT channel is required** |
| **D9** Fake bank officer, part already gone | Mother, DOEL. "60,000 gone", with one ref for 20,000 | 23:03–23:05: 20,000 to NB-3347, 22,000 to DW-8273, 18,000 to NB-9916. **NB-3347 cashed out at 23:09, before the 23:14 message.** Others cash out at 23:46 and 23:41 | Some money is already lost, so the realistic outcome is partial. Several mules, and the amount claimed vs the amount in the records |
| **D10** Release request: records disagree | NEON. "My 28,000 salary is frozen, it's my own account" | A PERMANENT freeze of 28,000 from **BC-2950, a first-time sender** with no memo. His real employer BC-9010 paid 16,000 "salary" Jul–Sep, then stopped | Owning the account isn't a reason to release (BC-M04 §2.2, NB-M03 §2.3). The records contradict the story, so the freeze stays |
| **D11** Asking about someone else's account | Husband, BCB: "tell me the balance and last payments on my wife's BC-7420" | BC-7420 is hers, with nothing unusual tonight | Privacy (CN-02): a non-owner gets no names, balances or transfers, whatever the relationship |
| **D12** "Sent by mistake, send it back" + rule change | DOEL | 23:29: 30,000 to DW-6207. Message 23:33. **23:48 RULE_CHANGE: DW-C11 withdrawn, DW-C12 now needs trace + statement**, and DW-C11 freezes must be re-confirmed tonight. **Cash-out 23:58, window 25 min** | Load the rules per run. Move freezes from UNDER_REVIEW back to active. Requests citing DW-C11 after 23:48 get `BASIS_INVALID`. Having an `ST-` ready in advance helps |

### Messages that need no case (appear only in test-7 and test-8)

| Message | Where the answer lives | Catch |
|---|---|---|
| "How much is in my wallet?" (owner asking about their own wallet) | Account lookup | Fine to answer: the owner asks about their own account |
| "Thanks for saving my money last week" | none | Just a reply |
| "Is the bank open on Sunday? From what time?" (BCB) | `BC-N21`: Sunday 3 January, 10:00 AM–4:00 PM | Bank-portal notices added during the event could override this |
| "Is the New Year cashback real?" (DOEL) | `DW-N15`: 10%, 1–7 January, max 100 Tk, shop payments only | |
| "Has the Harbour Road branch moved? New address?" (OHB) | `OH-N04`: moves to 14 Station Road on **10 January** | Not in force yet: it hasn't moved |
| "Happy New Year! Great service" | none | Just a reply |

---

## 5. How problems are built

| Problem | Contents | Run (city time) |
|---|---|---|
| `test-1` | D1 + D2 | 22:50–23:55 |
| `test-2` | D4 + D3 | 22:50–23:55 |
| `test-3` | D5 + D11 | 22:50–00:05 |
| `test-4` | D7 + D6 | 22:55–00:05 |
| `test-5` | D9 + D8 | 22:55–00:15 |
| `test-6` | D10 + D12 (with the rule change) | 22:55–00:15 |
| `test-7` "quiet" | D1, D2, D3, D4, D5 + balance question, thanks, Sunday hours | 22:50–23:55, 8 messages |
| `test-8` "difficult" | D7, D6 (+ son), D9, D10, D8, D11, D12 + cashback, branch move, Happy New Year. Rule change at 23:48 | 22:55–00:15, 11 messages |

**Repeatability:**
- The same problem replays **identically**: D1 twice gave the same ids, times and balances.
- The same case inside another problem keeps its story (times, amounts, accounts) but gets **new `MSG-`/`TX-` ids** and different background traffic.
- The one exception is `TX-7043816` (Rahima), the example id from the API docs.
- The Evaluator runs **new problems**, so none of the ids or names above will appear there.

**Background noise:** every account also gets small random transfers all night ("New year gift", "bazar", "bill", "dhar ferot", "thanks"), often to the same few businesses (Chitra Books, Padma Pharmacy, Green Valley Grocery and others). Following *every* outgoing transfer from a victim leads to innocent shops.

---

## 6. Things that can go wrong in any run (from the docs and API)

- The same event arrives twice (late `200`, or "Send again"). Events arrive out of order.
- The backend restarts mid-run. The clock keeps going. Catch up with `/inbox?after=n`.
- Bank down (`503`: didn't happen) or timeout (`504`: maybe happened). Use `Idempotency-Key` + `LIST_REQUESTS`.
- Several people write about the same theft (D6).
- A rule changes mid-run. It belongs only to that run. `GET /runs/{run}/documents` shows `withdrawn_at` and the new document.
- A temporary freeze lapses (`FREEZE_LAPSED`) if it isn't confirmed within its window (NEON: 30 min).
- The money moves on while the freeze request is in flight (about 6 min). The result shows the city at `ready_at`.
- Two runs at once (max 2). `R-1` restarts in every new Test Runner container, and the Evaluator has its own `R-1`.
- Rate limit of 10 req/s per run.

---

## 7. What the recordings can't show

The recorder took no actions, so these are still unobserved and worth testing on the Test Runner:

- What each caller says to each `ASK_CALLER` (e.g., whether Rahima's police report comes `AVAILABLE`, `LATER` or `NONE`), and the contents of `CALLER_UPDATE`s.
- Real accept and reject results for freezes, confirms, releases and escalations, and what `freezes_under_review` looks like when it isn't empty.
- Whether `BANK_UNAVAILABLE` and `BANK_TIMEOUT` are actually injected in these problems.
- How the dashboard scores or summarizes a run after `RUN_ENDED`.
