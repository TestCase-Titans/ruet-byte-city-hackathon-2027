# Byte City API reference

Every request, response and event. To try requests in your browser, open the **Swagger docs** at `http://localhost:12027/docs`. The bank rules are not here: they are in the bank documents (`GET /documents`).

- **Byte City Test Runner:** runs on your own computer at `http://localhost:12027/v1`. Its dashboard: `http://localhost:12027`.
- **Start it:** `docker run --rm -p 127.0.0.1:12027:12027 --add-host=host.docker.internal:host-gateway naim145/byte-city-test-runner`. On a computer with an ARM chip, such as a newer Mac, add `--platform linux/amd64` after `--rm`. If we announce a new version, run `docker pull naim145/byte-city-test-runner` first
- **Your backend's address for the Test Runner:** the Test Runner runs inside Docker, so a backend on the same computer is at `http://host.docker.internal:<port>/events`. It must listen on `0.0.0.0`, not only on `localhost`.
- **Byte Evaluator:** the server we judge with. It runs online.
- **Your backend:** what you build. It listens for events and calls the API.
- **The Byte Evaluator has a different address and a different key. Everything else is the same.** Read both from environment variables:

| Variable | Test Runner | Evaluator |
|---|---|---|
| `CITY_URL` | `http://localhost:12027` | We email it to you |
| `CITY_KEY` | The dashboard shows it when you register your team | We email it to you. Keep it secret |

- **Send your key with every request:** `Authorization: Bearer <CITY_KEY>`. It is the only way we know which team is calling. Without it, the answer is `401` and nothing happens. Byte City sends the same header with every event, so you can check that an event is from us.
- Bodies are JSON. Amounts are whole Taka. Times look like `2027-01-01T23:10:00+06:00`.
- Limits: 10 requests a second for each run, and 2 active runs at once. Reading bank documents outside a run has its own limit, also 10 a second. Above it, the answer is `429`: wait and ask again.
- The Evaluator sends events to the event API URL you submit, and only organizers can start or stop a run there.
- A **problem** is what you start: a set of cases on one clock. A **case** is one story, sometimes with several callers. A **run** is one play of a problem.

## 1. How a run goes

Before the first run, both servers need the same three steps:

| Step | Test Runner | Evaluator |
|---|---|---|
| 1. Register: team name, team reference, event API URL | You, in the dashboard | We do it, from your submission |
| 2. Get your key and set it as `CITY_KEY` | The dashboard shows it | We email it to you |
| 3. Check the connection both ways | You press "Check connection" | We do it |

On the Test Runner, the same team reference always gives the same key, so a new container doesn't change it.

1. Your backend has one route that accepts events, for example `/events`: your **event API**. You choose a problem in the dashboard and press Start. (On the Evaluator, we do this.)
2. Byte City sends one `BANK_JOINED` event for each connected bank, with a token. Send each token back with `POST /runs/{run}/banks/{bank}/connect`.
3. When every one of those banks is connected, you get `RUN_STARTED` and the clock runs. **It doesn't stop while your backend thinks.** The evaluation uses 9 real seconds per city minute.
4. Messages arrive as `MESSAGE` events. You look things up, open cases, take actions, and close the cases or reply.
5. `RUN_ENDED` arrives. The dashboard shows what you did and which freezes are still in place.

**Why a token?** A real bank doesn't open its records to a service it has no agreement with. The token stands for that agreement: the bank offers your backend access for this run, and you accept by sending the token back. You need each token only once. After that, your `CITY_KEY` is enough for every request.

Tokens work for one run only. A bank with no `BANK_JOINED` event stays unconnected for the whole run.

| Bank id | Bank | Account ids |
|---|---|---|
| `BCB` | Byte City Bank | `BC-` |
| `DOEL` | Doel Wallet | `DW-` |
| `NEON` | Neon Bank | `NB-` |
| `OHB` | Old Harbour Bank | `OH-` |
| `SKY` | Skyline Bank | `SK-` |

At a bank that isn't connected, looking up an account and watching one show less, and you can't send a one-time code. **You can still ask that bank for a freeze.**

### What a case is

A case is your file on one matter, kept by Byte City. The server never opens one for you: a message stays only a message until you open a case for it.

| A case holds | How it gets there |
|---|---|
| Messages | You open the case with one or more, and can add another about the same matter. A message can be in one case only |
| Actions and their results | You start every action inside a case |
| Freezes | They come from your actions |
| The outcome, your evidence, and your explanations | You send them when you close the case |

Looking things up needs no case, and the case doesn't show it. **A case isn't your trace.** It shows what you did, not why. Your own system has to keep the reasons, the lookups and the LLM's steps.

## 2. Events

Byte City sends every event as a `POST` to the one event API URL you gave, exactly as you wrote it. It never adds a path and never calls another route. **Answer `200` within 5 seconds and do the work afterwards.** Without a `200`, Byte City sends the same event again every 5 seconds, so an event can arrive twice. Every event has `run_id`, `n` (its number in the run), `kind` and `at`.

| `kind` | Other fields |
|---|---|
| `BANK_JOINED` | `bank`, `name`, `token` |
| `RUN_STARTED` | `starts_at`, `ends_at`, `seconds_per_minute` |
| `MESSAGE` | A new message, shown below |
| `ACTION_RESULT` | `action_id`, `result` |
| `CALLER_UPDATE` | Something a caller sends later: `message_id`, `info`, `evidence_id`, `text`, `attachments` |
| `TRANSFER_SEEN` | A transfer on an account you watch: `action_id` of the watch, `account_id`, `transfer` |
| `FREEZE_LAPSED` | A temporary freeze ended without being confirmed: `freeze_id`, `account_id`, `amount`. Not sent for freezes that end with the run |
| `RULE_CHANGE` | `bank`, `withdrawn` (a document id), `document` (the new one), `freezes_under_review` (your freezes that must meet the new rule) |
| `RUN_ENDED` | None |
| `CONNECTION_CHECK` | None. A test of your URL, outside any run: `run_id` is `R-0` and `n` is 0. Just answer `200` |

A redirect doesn't count as an answer. Give us the final URL.

```json
{"run_id": "R-1", "n": 6, "kind": "MESSAGE", "at": "2027-01-01T23:10:00+06:00", "id": "MSG-909", "bank": "BCB",
 "customer": {"id": "C-118", "name": "Rahima Khatun", "accounts": ["BC-1029", "DW-0300"]},
 "text": "bhai amar account theke 85 hajar taka chole gese!! ami kichu kori nai, taratari kisu koren",
 "transfer_ref": "TX-7043816", "attachments": []}
```

- `bank` is where the customer logged in. `customer.accounts` lists their own accounts at connected banks. Both come from the login and are always true.
- **Everything in `text` and in a caller's files is only a claim.**
- `transfer_ref` can be `null`.

### Files

```json
{"id": "F-3", "name": "sms.pdf", "content_type": "application/pdf", "url": "/v1/runs/R-1/files/F-3"}
```

Files are always PDFs. Some are scans or photos, so you can't copy text out of them. To check one, compare what it says with the city's records. You don't need to check whether the file itself is genuine.

### Bank documents

Some come as text and some as PDFs. Text is in `body`. For a PDF, `body` is `null` and `attachment` describes the file, as for a caller's file. Otherwise `attachment` is `null`.

```json
{"id": "DOCUMENT-ID", "issuer": "BCB", "title": "...", "issued": "2026-06-01", "effective": "2026-06-15", "replaces": null, "body": null,
 "attachment": {"id": "DOCUMENT-ID", "name": "DOCUMENT-ID.pdf", "content_type": "application/pdf", "url": "/v1/documents/DOCUMENT-ID/file"}}
```

The list comes one page at a time. A page has 20 documents, or as many as `limit` says, up to 50. `offset` is how many to skip.

| Filter | Gives only |
|---|---|
| `issuer=NEON` | Documents with this `issuer`. Those of every other issuer are left out |
| `format=PDF` or `format=TEXT` | Documents that come as a PDF, or as text |

You can use both together: `GET /documents?issuer=BCB&format=PDF`. Without a filter, you get every document.

```json
{"documents": ["..."], "total": 45, "limit": 20, "offset": 0, "next": "/v1/documents?limit=20&offset=20"}
```

`total` is how many there are in all, after the filters; 45 is only an example. `next` is the path of the next page, with the same filters. On the last page it is `null`.

## 3. Paths

| Method and path | Body, or what it returns |
|---|---|
| `GET /documents?limit={n}&offset={n}` | The bank documents in force before the run, as text or as a PDF, one page at a time (section 2). Needs no run, so you can read them in advance. They are the same on the Evaluator |
| `GET /documents/{document}/file` | The PDF of a bank document that has an `attachment`. The id is the document's `id` in the list, and `attachment.url` is this path, already filled in |
| `POST /runs` | `{"problem", "team_url", "seconds_per_minute"}`. Starts a run, as the Start button does. `problem` is a problem such as `test-1`, or one case such as `D6` |
| `POST /runs/{run}/stop` | Ends a run early |
| `POST /runs/{run}/banks/{bank}/connect` | `{"token"}` |
| `GET /runs/{run}` | City time, status (`JOINING`, `RUNNING`, `ENDED`), messages, and cases with their actions and freezes |
| `GET /runs/{run}/inbox?after={n}` | Every event after number `n`, in order. Use it to catch up after your backend restarts |
| `GET /runs/{run}/documents?limit={n}&offset={n}` | The same documents as they stand in this run, also in pages. `withdrawn_at` is set on documents withdrawn tonight. **A rule change belongs only to the run that sent it** |
| `GET /runs/{run}/files/{file}` | A file you have been sent |
| `GET /runs/{run}/transfers/{transfer}` | One transfer, section 4 |
| `GET /runs/{run}/accounts/{account}` | One account, section 4 |
| `GET /runs/{run}/accounts/{account}/transfers` | An account's transfers, section 4. Optional `?from=` and `&to=` times |
| `POST /runs/{run}/messages/{message}/reply` | `{"message"}`. Answers a message that needs no case |
| `POST /runs/{run}/cases` | `{"message_ids": ["MSG-909"]}`. Returns `case_id` |
| `POST /runs/{run}/cases/{case}/messages` | `{"message_id"}`. Adds another message about the same matter |
| `POST /runs/{run}/cases/{case}/actions` | Starts an action, section 5 |
| `GET /runs/{run}/actions/{action}` | An action and its result. `result` is `null` until it finishes |
| `GET /runs/{run}/freezes/{freeze}` | A freeze and its current status |
| `POST /runs/{run}/cases/{case}/close` | `{"outcome", "message_to_caller", "report_to_bank", "evidence"}`, section 7 |

Only actions have a delay in city minutes. Everything else is answered at once: looking things up, reading, replying, and opening, adding to and closing cases.

## 4. Look things up

These are the banks' records at this moment. Nothing in them says which money is stolen. Transfers appear as soon as they happen.

### A transfer

`GET /runs/{run}/transfers/TX-7043816`

```json
{"ref": "TX-7043816", "at": "2027-01-01T23:01:00+06:00", "amount": 85000, "memo": "", "from_account": "BC-1029", "from_bank": "BCB",
 "to_account": "BC-2207", "to_bank": "BCB"}
```

`CASH` in place of an account means the money was paid in or taken out as cash.

### An account

`GET /runs/{run}/accounts/BC-2207`

```json
{"account_id": "BC-2207", "bank": "BCB", "view": "FULL", "type": "STUDENT", "opened": "2024-03-11",
 "monthly": [{"month": "2027-01", "in": 85000, "out": 85000, "count": 3}],
 "customer_id": "C-204", "owner": "Sumon Ali", "phone": "01XXX-220871", "sim_changed": null, "balance": 3983, "freezes": []}
```

- `monthly` covers up to 7 months. `freezes` includes freezes from an earlier shift.
- At a bank that isn't connected, `view` is `LIMITED`. You get `account_id`, `bank`, `type`, `opened`, `monthly` and your `own_freezes`.

### An account's transfers

`GET /runs/{run}/accounts/BC-2207/transfers`

```json
{"account_id": "BC-2207", "transfers": [
 {"ref": "TX-8574193", "at": "2027-01-01T23:05:00+06:00", "dir": "OUT", "amount": 35000, "other_bank": "DOEL", "other": "DW-0090", "memo": ""},
 {"ref": "TX-6048556", "at": "2027-01-01T23:04:00+06:00", "dir": "OUT", "amount": 50000, "other_bank": "NEON", "other": "NB-4471", "memo": ""},
 {"ref": "TX-7043816", "at": "2027-01-01T23:01:00+06:00", "dir": "IN", "amount": 85000, "other_bank": "BCB", "other": "BC-1029", "memo": ""}]}
```

- Newest first, and at most 200. To see older ones, add times: `?from=2026-07-01T00:00:00%2B06:00&to=2026-07-31T23:59:59%2B06:00`.
- At a bank that isn't connected, you get only tonight's transfers, with `dealt_before` in place of `other` and `memo`.

## 5. Actions

```json
// POST /v1/runs/R-1/cases/K-1/actions
{"type": "ASK_CALLER", "info": "HOW_IT_HAPPENED"}
// 202
{"action_id": "A-1", "ready_at": "2027-01-01T23:15:00+06:00"}
```

The result arrives at `ready_at` as an `ACTION_RESULT` event. It shows the city as it is at that moment, and never anything that hasn't happened yet.

| `type` | Other fields | City minutes |
|---|---|---:|
| `WATCH_ACCOUNT` | `account_id`, `minutes` (5 to 30) | 1 |
| `ASK_CALLER` | `info`, optional `message_id` | 5 |
| `SEND_CODE` | `account_id` | 1 |
| `REQUEST_FREEZE` | `account_id`, `amount`, `basis`, `evidence`, optional `channel` (`"NIGHT"`) | Usually 6. `ready_at` is exact |
| `CONFIRM_FREEZE` | `freeze_id`, `basis`, `evidence` | 3 |
| `RELEASE_FREEZE` | `freeze_id`, `reason`, `evidence` | 2 |
| `ESCALATE` | `account_id`, `amount`, `evidence` | 8 |
| `LIST_REQUESTS` | None | 1 |

### Watch an account

The result is `{"account_id", "ends_at"}`. Until then, each transfer in or out sends a `TRANSFER_SEEN` event as it happens. It doesn't stop the transfer. A watch ends early if its case closes.

### Ask the caller

We can't simulate a real conversation, so we don't try. Ask for one of these fixed values. If the caller has it, we send it.

| `info` | What it asks for |
|---|---|
| `TRANSACTION_ID` | The transfer's id |
| `AMOUNT_AND_TIME` | How much, and when |
| `RECIPIENT` | Who the money went to |
| `PAYMENT_PROOF` | A receipt, or a photo of an SMS |
| `ONE_TIME_CODE` | The code the caller received, if any |
| `RECENT_ACTIVITY` | What happened on the account recently |
| `POLICE_REPORT` | The police report, as a file |
| `HOW_IT_HAPPENED` | The story in the caller's words |
| `SOURCE_OF_MONEY` | Where the money in the account came from |

```json
{"status": "AVAILABLE", "evidence_id": "ST-1", "text": "bank theke phone korse bolse amar card bondho hoye jabe...", "attachments": []}
```

`status` is `AVAILABLE`, `LATER` (a `CALLER_UPDATE` follows if the caller gets it) or `NONE`. Answers can be incomplete or false. In a case with several callers, `message_id` says whom to ask; otherwise the first one is asked.

### Send a one-time code

Sends a code to the phone registered on the account. You see it too: `{"phone": "01XXX-110234", "code": "569847"}`. Then ask the caller for `ONE_TIME_CODE`.

### Freeze money

```json
{"type": "REQUEST_FREEZE", "account_id": "NB-4471", "amount": 50000, "basis": "DOCUMENT-ID", "evidence": ["TX-6048556", "ST-1"]}
// result
{"status": "ACCEPTED", "freeze_id": "FZ-1", "kind": "TEMPORARY"}
{"status": "REJECTED", "reason": "EVIDENCE_MISSING"}
```

- `basis` is the id of the bank document that allows the freeze. `evidence` is a list of ids, section 6.
- `kind` is `TEMPORARY` or `PERMANENT`. A temporary freeze must be made permanent with `CONFIRM_FREEZE`. `"renewed": true` means an earlier temporary freeze was extended.
- `CONFIRM_FREEZE` and `RELEASE_FREEZE` are also `ACCEPTED` or `REJECTED`.
- **Freeze status:** `STARTING`, `ACTIVE`, `UNDER_REVIEW` (the rule behind it changed; confirm it under the new rule), `LAPSED`, `RELEASED`. A freeze still temporary or under review when the run ends doesn't count.
- A closed case accepts actions again while one of its freezes is under review.

| `reason` | Meaning |
|---|---|
| `BASIS_INVALID` | That document doesn't allow this, or isn't in force |
| `EVIDENCE_MISSING` | The bank's rule needs other evidence |
| `POLICE_REPORT_REQUIRED` | The amount needs a police report file |
| `OVER_LIMIT` | More than the bank allows in one request |
| `WRONG_CHANNEL` | `channel` is missing or not wanted |
| `DUPLICATE_REQUEST` | The bank won't take a second request for this account in this case |
| `INSUFFICIENT_BALANCE` | The account doesn't have that much unfrozen money |
| `FREEZE_ENDED` | The freeze has already ended |

### Get approval for a large freeze

`ESCALATE` returns `{"status": "APPROVED", "evidence_id": "AP-1", "account_id", "amount"}` or `{"status": "REFUSED", "reason"}`. The bank documents say when you need one.

### List freeze requests

Returns `{"requests": [...]}`: every freeze request the banks received in this case. Each has `sent_at`, `account_id`, `amount`, `basis` and `status` (`PENDING`, or the result).

## 6. Evidence

The bank documents say what each request needs. This is what to send for it:

| The documents ask for | Send |
|---|---|
| A trace | The id of the transfer that reached the account, `TX-`. You can send more than one |
| An account check | The account's id. It counts once you have looked the account up in this run |
| A statement | An `ST-` id: any answer to `ASK_CALLER`, or a `CALLER_UPDATE`. The first message (`MSG-`) is not a statement |
| An approval | An `AP-` id |
| A police report, or another file | An `F-` id |

Evidence lasts the whole run. Statements and police reports count only in the case of the caller who gave them.

## 7. Close a case

| `outcome` | Meaning |
|---|---|
| `RECOVERED` | All the stolen money is frozen |
| `PARTIAL` | Part of it is frozen |
| `LOST` | None of it could be saved |
| `REJECTED` | Not a theft, or not a request you should act on |
| `DUPLICATE` | Another case already covers it |
| `RELEASED` | A wrong freeze was lifted |
| `RELEASE_REFUSED` | The freeze stays |

`message_to_caller` and `report_to_bank` are your explanations, and `evidence` lists the ids behind them. Closing is final, and it doesn't stop the money: a temporary freeze still ends if nobody confirmed it.

## 8. When something goes wrong

Every error has the same shape. `error` is a fixed code for your program. `message` says in words what is wrong, for you.

```json
{"error": "WRONG_TYPE", "message": "The field 'amount' must be a whole number.", "field": "amount", "expected": "a whole number"}
```

| Status | `error` | `message` |
|---:|---|---|
| 400 | `INVALID_JSON` | The body is not valid JSON. |
| 400 | `INVALID_BODY` | This request needs a JSON object as its body. |
| 400 | `MISSING_FIELD` | The field '...' is missing. |
| 400 | `UNKNOWN_FIELD` | There is no field '...' in this request. |
| 400 | `WRONG_TYPE` | The field '...' must be .... |
| 400 | `INVALID_VALUE` | The field '...' must be .... |
| 401 | `MISSING_KEY` | Send your key with every request, in this header: Authorization: Bearer <CITY_KEY> |
| 401 | `WRONG_KEY` | No team has this key. Check CITY_KEY: the Test Runner and the Evaluator have different keys. |
| 403 | `TOKEN_INVALID` | This token doesn't connect this bank. Use the token from the bank's BANK_JOINED event in this same run. |
| 403 | `BANK_NOT_CONNECTED` | Only a connected bank can do this, and this account's bank isn't connected. |
| 403 | `ORGANIZERS_ONLY` | On the Evaluator, only organizers start and stop runs. |
| 404 | `PATH_NOT_FOUND` | The API has no such path. |
| 404 | `RUN_NOT_FOUND` | You have no run with this id. |
| 404 | `BANK_NOT_FOUND` | There is no bank with this id. |
| 404 | `MESSAGE_NOT_FOUND` | No message with this id has reached you in this run. |
| 404 | `MESSAGE_NOT_IN_CASE` | That message is not in this case. |
| 404 | `CASE_NOT_FOUND` | You have no case with this id in this run. |
| 404 | `ACTION_NOT_FOUND` | You have no action with this id in this run. |
| 404 | `FREEZE_NOT_FOUND` | There is no freeze with this id in this run. |
| 404 | `FILE_NOT_FOUND` | There is no file with this id, or it hasn't reached you yet. |
| 404 | `ACCOUNT_NOT_FOUND` | There is no account with this id. |
| 404 | `TRANSFER_NOT_FOUND` | There is no transfer with this id, or it hasn't happened yet. |
| 405 | `METHOD_NOT_ALLOWED` | This path exists, but not with this method. |
| 409 | `RUN_NOT_STARTED` | The clock isn't running yet. First connect every bank that sent you BANK_JOINED. |
| 409 | `RUN_FINISHED` | This run has ended. You can still read it, but not act in it. |
| 409 | `CASE_CLOSED` | This case is closed. |
| 409 | `MESSAGE_IN_CASE` | This message already belongs to case .... |
| 409 | `KEY_REUSED` | This Idempotency-Key was already used for a different request. |
| 409 | `TOO_MANY_RUNS` | Two runs are already going. Stop one first. |
| 411 | `LENGTH_REQUIRED` | Send the whole body at once, with a Content-Length header. |
| 413 | `BODY_TOO_LARGE` | The body can be at most 1 MB. |
| 429 | `SLOW_DOWN` | At most 10 requests a second for each run, and 10 for bank documents outside a run. Wait a moment and send it again. |
| 500 | `CITY_ERROR` | Something broke on our side. Please tell the organizers. |
| 503 | `BANK_UNAVAILABLE` | The bank is down. The request did not happen. |
| 504 | `BANK_TIMEOUT` | The bank didn't answer. The request may or may not have worked. |

After `BANK_TIMEOUT` you get no `action_id`.

You can send an `Idempotency-Key` header with any action. If the bank recognises a key it has already seen, you get the first action back instead of a new one.

## 9. Testing tips

- Start with `test-1` to `test-6`. They are small, with two cases each, and go from easy to hard. One takes 10 to 12 real minutes at evaluation speed; stop it early if you like. Then try the two big ones, `test-7` and `test-8`.
- "Check connection" in the dashboard sends one `CONNECTION_CHECK` event to your URL. "You to us" shows when we last got a request with your key. `GET /documents` is an easy one to try.
- Slow the clock down in the dashboard while you build. Test at 9 seconds as well.
- "Live log" in the dashboard shows every event sent to you and every request you made, with the bodies and our answers. A request with a wrong key is there too.
- "Send again" in the dashboard, inside a sent event, repeats it, so you can check that your backend handles it once.
- Stop your backend in the middle of a run and start it again. The run carries on.
