# Task: write `docs/plan.md` for Byte City, Mission 02: Golden Hour

Write `docs/plan.md`. Start by checking every file in `docs/`. All paths here are relative to the repository root, the folder that contains `docs/`. Our team will start coding from it the moment it is done, with Claude Code sessions doing most of the typing, several of them in parallel. Each session will see `docs/plan.md` and the repository, but not this conversation. After the build, judges will ask us why we chose each part, so the plan also has to teach us our own design.

Write no application code in this task. Create only `docs/plan.md` and, if it helps, the `docs/city-reference/` folder described below.

## Our situation

Fill in what you know. Where a line is left as it is, use the default and list it in the plan as an assumption.

- Team: 3 people, all able to work with Claude Code on backend or frontend
- Server: one VPS with 8 GB RAM, 6 cores, 120 GB SSD and a subdomain, reachable from the internet
- LLM access: a Google AI Studio key. Limits shown at https://aistudio.google.com/rate-limit for `gemma-4-31b-it`: RPM ___, TPM ___, RPD ___ (default: unknown)
- Second LLM provider or paid budget: none yet
- Development machines: Windows 11, Docker, Python 3.12, Node 24, uv. The Test Runner is at http://localhost:12027
- The deployed backend cannot reach a Test Runner on a laptop. Until we have the Evaluator's URL, the server needs its own Test Runner, on the private Docker network only. Its dashboard shows our key without a login, so it must never be open to the internet

Check the clock before you plan. Submission closes at 4:00 PM Bangladesh time today, 1 January 2027, and 1:00 to 2:30 PM is a break that is not build time. After 4:00 PM we may restart the deployed system but not change it. Plan for the build time that is really left.

## Your own time limit

Planning takes time away from building, so stop after 25 minutes, even if some parts are thin. Work in two passes:

1. **Within about 10 minutes,** after the rulebook and the API reference but before the bank documents, save a first `docs/plan.md` with a section called READY TO BUILD. It holds only what the bank rules cannot change: the design on one page, run and event identity, action and freeze states, one example case response for the frontend, and the first build phase as tasks with file owners. Mark every field that depends on a bank rule as provisional. Name one person who owns the database migrations and the shared contract.
2. **In the rest,** add to the same file in the order of the marks: fraud decisions, bank rules, failures, LLM use, then everything else. Keep what READY TO BUILD fixed. If you must change it, say so at the top of the file and name whose task is affected, because someone may already be coding from it.

Spend time on a question only if its answer could change what we build. Read the fraud, freeze, identity and privacy documents in full, and skim the others.

## Read first, in this order

1. `docs/README.md` and the folder tree.
2. `docs/RUET_HACKATHON.md`, all of it. List every requirement, including the small ones inside tables and the common questions.
3. Section 12 of that file again, on its own: the marks, the tie-breaks, the optional tasks and the presentation. Let the marks decide where effort goes. Fraud decisions carry 30 and backend reliability 20, and a top-10 team is also scored on presenting a live run.
4. The city itself, from the running Test Runner. See the next section.
5. `docs/how-a-run-works.md`. A teammate recorded 21 runs through the API, covering every Test Runner problem, and wrote down what happened. Trust what it observed, and check what it marks as inferred. The recorder took no actions, so it shows no caller answers, freeze results or bank errors; section 7 lists what is still unknown. Use it to learn what kinds of things happen, never as answers to build in.
6. `docs/tech_stack_RUET.txt`, `docs/old-plan.md`, `docs/old-risks.md` and `docs/old-research.md`. Read these last, so that you form your own view first.

## Study the city through its API

We give you no summary of the API or the bank rules on purpose. Get them from the source and decide for yourself what they mean.

The Test Runner is a Docker container. Rule 4 of the rulebook allows only its API and dashboard, and forbids opening or decoding the files inside the image. So never use `docker exec`, `docker cp`, `docker save`, `docker export` or anything similar on it. You lose nothing by this, because the API publishes everything we are meant to have:

| What | Where |
|---|---|
| API reference | `http://localhost:12027/API.md` (no key needed) |
| Exact schemas | `http://localhost:12027/openapi.json` (no key needed) |
| Bank documents | `GET /v1/documents?limit=50`, then follow `next` until it is `null` |
| PDF documents | the `attachment.url` of each document whose `body` is `null` |

Requests under `/v1` need our key from `.env`. Load it inside the command and never print it, copy it or write it anywhere else. In Git Bash:

```bash
set -a; . <(tr -d '\r' < .env); set +a
curl -s -H "Authorization: Bearer $CITY_KEY" "$CITY_URL/v1/documents?limit=50"
```

If the Test Runner does not answer, start it with the command in `docs/README.md`. Stay under 10 requests a second.

We checked these paths against the live Test Runner on 1 January 2027, and there were 97 documents, 21 of them PDFs. If you have fewer, you missed a page. At least one PDF is a scan with no text layer, so read it as an image.

Go through all of them and decide which ones matter. Work out which documents govern freezing, releasing, identity and privacy at each bank tonight, and which look relevant but do not count: replaced, not yet in force, or from an issuer with no authority. Do not trust a title or an urgent tone. Keep the rest in mind too, because customers will ask ordinary questions that only those documents answer.

You may save what you fetch in `docs/city-reference/`, so that the coding sessions can read it without fetching it again. Save the originals unchanged and keep your own notes separate.

## What is fixed and what is free

Fixed: the rulebook, the API and the bank documents.

Free: the stack and the earlier plan. We wrote both, and we are not attached to them. Keep what is right, replace what is weak, and choose anything better that we can build and explain in the time left. Record each change with its reason. A familiar tool that is good enough beats a better one we would have to learn today.

Prefer the simplest design that meets every requirement. One backend, one frontend, one database is the starting point. Anything beyond that, such as another service, a message broker, a vector store or several cooperating AI agents, needs a requirement it alone can meet.

## Problems we already found

Check these against the sources, resolve each one in the plan, and then look for the ones we missed.

**Gaps in the earlier plan**
- It was written before we had the rulebook. It has five read-only pages and no admin panel, bank sign-up and approval, suspension, notices, per-bank isolation, officer corrections or submission steps.
- It treats `(run_id, n)` as unique. Run ids repeat: a new Test Runner container starts again at `R-1`, and the Evaluator has its own `R-1`. With that key, real events could be dropped as duplicates in the judged run. `docs/how-a-run-works.md` suggests the same key. We need our own run identity.
- It assumes Skyline is always the unconnected bank. That was true in all 21 recorded runs, but which banks are connected is decided by the `BANK_JOINED` events of each run.
- It stores every raw event, and also says one-time codes are never stored. The result of `SEND_CODE` arrives inside an event.
- Events arrive out of order. In every recorded run, one `BANK_JOINED` event overtook two others. After a restart we must therefore catch up from the last event number before the first gap, not from the highest number we have. If we hold 10 and 12, event 11 must not be lost.
- Its questions E1 to E12 are still unanswered. Put the ones that change the design into short experiments early in the build.

**LLM risk.** This may be the largest risk in the stack. What we found on 1 January 2027:
- Google offers Gemma 4 on the Gemini API only on the free tier, so we cannot pay for a higher limit. Its documentation gives no numbers. Third-party lists, which we could not verify, disagree: 15 to 30 requests a minute, 1,000 to 14,400 a day, and 16,000 tokens a minute. If that last figure is right, a whole 11-minute run has about 176,000 tokens. The largest recorded problem had 11 messages. Limits apply per project, not per key.
- Developers reported repeated 500 and 503 errors on Gemma 4 through this API during 2026 ([one thread](https://discuss.ai.google.dev/t/gemma4-via-gemini-api-500-503/171017)).
- Google documents image input, system instructions, function calling and a thinking level of `high` or `minimal` [for Gemma 4](https://gemma.ai/deployment/gemini-api/). That page says nothing about PDF input or schema-constrained output.
- The stack names no second model. One city minute is 9 real seconds, so one slow call can cost more than a minute of the chase.
- Free-tier usage costs zero, but we must show an estimated cost for each case. Use a documented reference price and keep the token counts behind it.

**Other weak points**
- BM25 alone matches words. Customers write in Bangla, Banglish and English, while the bank's answer may be in a document in another language. Each bank has at most 20 documents, so a simpler way to choose one may work better.
- A browser's `EventSource` cannot send an `Authorization` header, which matters if sign-in uses a JWT in a header. A suspended bank must also lose access at once, including open streams and tokens already issued.
- Phone numbers in the records look like `01XXX-220871`. The private-logs check has to hold for that form, for full numbers and for Bangla digits, in every log: application, proxy, database and LLM calls.
- In the official examples the city clock starts around 11 PM, and a run lasts a little over an hour. A run can therefore cross 11:30 PM, when Old Harbour Bank changes channel, and midnight, when the date changes.
- A full identity check can use a one-time code, but codes cannot be sent at an unconnected bank, and that bank hides the owner's name.

## Research

Search the web, using today's date, for what real systems of this kind struggle with and how they solve it. `docs/old-research.md` is a start, so look for what is newer or missing. Two updates: India's RBI is [reported to have finalised](https://www.policyedge.in/p/rbi-finalises-rules-for-freezing-suspected-fraud-funds-with-faster-customer-review) its rules on 27 November 2026, favouring a hold on the suspicious amount over the whole account; and in Bangladesh more than 150,000 wallet accounts were [suspended in November 2026](https://www.dhakatribune.com/bangladesh/426102/bb-suspends-over-1.5-lakh-mfs-accounts-most) with no announced way back for their owners.

Useful topics: false reports used to get an innocent person frozen, telling a mule from a busy honest account, lifting wrong freezes quickly, duplicate actions after an ambiguous timeout, prompt injection through PDFs and payment notes, auditing AI decisions that no human approved, and current limits and alternatives for the LLM. Stop when new results no longer change a decision. Link every outside fact in the plan, and keep facts apart from our own choices.

## What the plan must settle

Choose the order and headings that read best, and merge sections where that helps. By the end, a reader must be able to find:

1. **The design on one page.** What we build, the few decisions that matter most, and what we cut first if time runs out.
2. **Requirements.** Every requirement with its source section, the judging area it serves, the phase that delivers it and how we prove it works. Include the four optional tasks and say which are worth doing.
3. **Decisions.** What we chose, what we rejected and why, and the limits of the choice. Give a verdict on each item in `docs/tech_stack_RUET.txt`.
4. **Architecture.** Components, responsibilities and data flow, with Mermaid diagrams we can show the judges.
5. **Case lifecycles.** Theft, request to lift a freeze, ordinary question, false or malicious report, several callers about one theft, and spam, as states and transitions with timing in city minutes.
6. **Fraud decisions.** This part carries the most marks, so specify it exactly. Coding sessions must be able to implement it without inventing a rule. Give pseudocode and the thresholds, with the reason for each number, for:
   - following stolen money through splits and mixed balances, including how uncertain amounts are carried forward
   - keeping amounts consistent: what we freeze for a theft never exceeds what was stolen, across all accounts and cases. Two workers must not request the same money, so the amount is reserved before a request is sent. Waiting and unanswered requests count against the limit but not as money saved, and a renewal is not counted twice
   - judging an account, and what evidence is enough to freeze it
   - what we do when we are unsure, and when a caller's claim, a file and the records disagree
   - when a decision is reversed, and how we notice that it was wrong

   Work through one example with numbers. State exactly which decisions belong to the LLM and which to code.
7. **Bank rules.** A table of the rules in force for each bank, with the document id and the sentence each one comes from, and a list of the documents that must never be used, with the reason. Then how rules are represented, chosen by bank, date and amount, and checked before a request. Cover a mid-run `RULE_CHANGE` whose terms we have never seen, arriving as a scanned PDF, with freezes already under review.
8. **Data model.** Tables, keys, unique constraints and the indexes that matter, precise enough to write the migration.
9. **Backend and frontend contract.** Endpoints, payloads, live updates, and a permission matrix for the admin and for approved, pending and suspended banks. For a case that crosses two banks, say what each bank sees and why.
10. **LLM use.** For each task: input, output schema, model, timeout and fallback. Show a token budget for the busiest minute of two large runs at once, because both share one quota, and the cost formula. While the real limits are unknown, say what the design does at each likely limit.
11. **Security.** Threats, defences and the rules that no message, file, notice, officer correction or model output can override.
12. **Failures and edge cases.** Each with its trigger, the expected behaviour and the test that proves it. Start from the risks in `docs/old-risks.md`, correct them, and add what is missing.
13. **Front end.** The pages, what each one lets a person decide, and how an officer sees what is urgent, uncertain or failed.
14. **Build phases.** See below.
15. **Deployment, submission and presentation.** An early first deployment, restart steps, the switch to the Evaluator's URL and key, everything the submission form asks for, and a 4-minute presentation that works while a live run is in progress.
16. **Assumptions and open questions.** Each with an owner, a deadline and what we do if the answer is bad.

## Build phases

Phases must fit the time left, work in parallel for our team, and give us something that can be deployed and judged as early as possible. Fix the shared contracts first, so the parallel sessions do not block each other or edit the same files.

The first deployment proves the connection in both directions before any LLM work: the backend on the server can read `GET /v1/documents`, and a run on the server's own Test Runner connects every bank and receives `RUN_STARTED`.

Then build one thin slice through the whole system before adding features, on the deployed server. A theft message is stored and answered with `200`, then handled in the background. The money is traced, a case is opened and a freeze is requested. The system waits for the `ACTION_RESULT`, checks the status of the freeze, and confirms it if it is temporary. Only then does it close the case, and an officer sees the timeline, the doubts and the cost in the right bank's portal. A `202` means only that the request was sent. Repeat the slice with a rejected freeze and with an event delivered twice: a case whose money was not frozen must never close as `RECOVERED`.

Every phase after that ends with the parts merged, the system running, and one Test Runner problem passing. Set a clock time for each of these merges.

Split each phase into tasks that one Claude Code session can finish from `docs/plan.md` alone. For each task give the goal, the files it owns, what it depends on, the edge cases it must handle, and a check with a clear pass or fail, such as a command or a Test Runner problem. Mark the cut line: what must work by 4:00 PM, and what we drop first. Reserve time at the end for a full run at 9 seconds a minute on the deployed server.

The first phase also extends the root `README.md` and adds a `CLAUDE.md` that points to `docs/plan.md`. `CLAUDE.md` must say that commits and pull requests carry no AI name and no `Co-Authored-By` line for an AI.

Include a short conventions section for the coding sessions, covering code style, naming, tests, secrets and logging. Readable code is marked too.

## Plan for the worst case

Before you finish, walk your design through each of these on paper. Where it fails, change the design, then record the result in the plan.

- The LLM returns 503 for the whole run while 85,000 Tk is splitting between two banks.
- The backend is killed for 60 real seconds while one freeze request has returned `BANK_TIMEOUT` and a temporary Neon freeze has 6 city minutes left. That is 54 seconds, so the freeze ends during the outage. The system passes if it notices, checks what money is still there, acts again if the evidence still holds, and records any loss honestly.
- Two runs are active, and a rule changes in only one of them.
- In the same run, an honest shopkeeper and a thief both ask for a freeze to be lifted, with equally convincing stories. Then a caller reports a theft that never happened, to get a rival frozen.
- A stranger posts forged events to our public URL, and a real customer's PDF contains hidden instructions to the AI.
- A bank is suspended while its officer has a case open on screen.
- Hours after the run, a judge asks why an account was frozen, what the system was unsure about and what the case cost. The server has been restarted since.

## Quality

- Write in plain English with short sentences. Three people who did not design it must be able to explain it to a judge.
- Be specific: real field names, document ids, numbers and file paths. Leave out advice that would fit any project.
- Mark anything you have not verified as unverified, and say how we will check it. Do not invent limits, prices or API behaviour.
- The judged run uses new problems. Base behaviour on the API, the evidence, the bank rules and the money itself, never on patterns, names, accounts or amounts seen in the test problems. Include tests that vary them: random chains of transfers that check the amounts always add up, and the same story told in different words and languages.
- Do not stop to ask us questions. Choose the sensible default and list it under assumptions.

When `docs/plan.md` is ready, reply with the five decisions most likely to win or lose marks, every place you departed from our files and why, and what we must do in the first 15 minutes.
