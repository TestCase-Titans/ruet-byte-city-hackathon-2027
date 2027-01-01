# 1. Research: how existing systems work

Researched on 1 January 2027. Facts from the web carry a link. Lines marked **Decision** are our own choices.

## Summary

- We found no existing product that does this whole job. Three kinds come close: national fraud helplines, mule-account detectors, and AI assistants for fraud investigators.
- They share four weaknesses: **delay, losing the money after the first hop, freezing innocent people, and not being able to show why a decision was made.**
- Our design targets those four.

A *mule account* is an account used to receive and pass on stolen money. A *hop* is one move of the money from one account to the next.

## Why it matters now: Bangladesh

| Fact | Source |
|---|---|
| In 2025, 81,423 fraud incidents were detected across mobile financial services (MFS), cheques and cards. Losses passed BDT 926 million, and about 89.3% was not recovered | [Bonik Barta, 22 Nov 2026](https://en.bonikbarta.com/business/xw7UoGRcfo2m3zqk), citing Bangladesh Bank's Payment Systems Report 2025 |
| For MFS alone, losses were BDT 813.2 million and only 8.7% was recovered | Same |
| In December 2026, money was stolen from customers of several banks. One-time codes were obtained by deception, and part of the money went to MFS accounts and was quickly cashed out | [Prothom Alo, 22 Dec 2026](https://en.prothomalo.com/bangladesh/ux3s1e8pl0) |
| bKash paused its bank-linked services at the banks' request | [The Daily Star, 21 Dec 2026](https://www.thedailystar.net/business/news/bkash-suspends-bank-linked-services-keeps-wallet-running-4366081) |

Byte City document `CN-03` says the same about wallets: money is usually withdrawn from them sooner than from banks.

## Existing systems

### A. India's 1930 helpline and CFCFRMS (the closest match)

1. The victim calls 1930 or files online and receives a reference number.
2. Police screen the complaint and enter it in the system.
3. Banks receive an electronic notice and hold the money if it is still there.
4. If it has moved, the bank reports where it went, and the next bank is asked.

Result: from April 2021 to November 2025, about ₹7,647 crore was stopped out of about ₹52,969 crore reported. Only about ₹167 crore went back to victims ([Prashant Kanha, 2026](https://www.prashantkanha.com/ncrp-cfcfrms-cyber-fraud-sop-2026/)).

Known problems:

- Money held for long periods, innocent accounts frozen, and no clear way to get a freeze lifted (same source)
- Freezing a whole account. In a 2026 Karnataka High Court case, a bank could not freeze an entire account when the police direction covered only ₹25,000 ([The Week, 25 Sep 2026](https://www.theweek.in/news/biz-tech/2026/09/25/bank-account-freeze-over-upi-cyber-fraud-what-are-your-rights.html))
- A **draft** RBI rule from September 2026 would hold only the suspected amount, notify the customer the same day, and cap a hold at 60 days ([Inc42](https://inc42.com/buzz/rbi-floats-draft-rules-to-standardise-account-blocking-in-cyber-fraud-cases/)). We did not check whether it became final.

### B. Mule-account detection: MuleHunter.ai (RBI Innovation Hub)

Scores accounts by unusual behaviour and gives banks a ranked list. The bank still decides whether to freeze. It was running at 31 banks as of 11 December 2026 ([Digit, 29 Dec 2026](https://www.digit.in/news/general/rbi-deploys-ai-tool-across-banks-to-catch-fraudsters-here-is-everything-you-should-know.html)). We found no independent accuracy test.

### C. Network analysis of payments

The UK's FCA found that cash-out was concentrated **between the second and fifth mule accounts**, most of all at the second. No single institution necessarily sees the whole chain ([FinTech Global, 7 Oct 2026](https://fintech.global/2026/10/07/banks-risk-missing-mule-networks-beyond-the-first-hop/)).

### D. AI investigation assistants: Feedzai, Sardine, Unit21

AI gathers evidence, summarises and drafts reports, and people approve the decision. Sardine describes three ways such agents fail ([Sardine, Feb 2026](https://sardine.ai/blog/agentic-ai-financial-crime-failure-modes)):

| Failure | Fix |
|---|---|
| Too much context and too broad a task lead to invented stories | Small, specific tasks; ordinary code fetches the data |
| Normal activity is treated as suspicious | Ask specific questions: is this normal for this kind of business? |
| Nobody can reproduce or defend the conclusion | Deterministic data, stated uncertainty, a written record |

**The key difference for us:** no human can approve anything during a run. Strict rules in code must take the place of that approval.

## Tracing money that has been mixed

Suppose 50,000 stolen Taka arrive in an account that already held 30,000, and then 40,000 leave. How much of that was stolen? Common methods ([Mondaq/HKA](https://www.mondaq.com/unitedstates/forensic-accounting/1455984/following-the-money-forensic-accounting-tracing-methods-best-practices), [Light Blue Touchpaper](https://lightbluetouchpaper.org/?p=8632)):

| Method | Assumes | Problem for us |
|---|---|---|
| FIFO | Money that arrived first leaves first | Can show stolen money still present after a mule has moved it on |
| LIBR | The holder spends their own money first | The opposite of how a mule behaves |
| Pro rata / haircut | Each payment is a proportional mix | Spreads a little suspicion everywhere |
| Poison | Any contact taints the whole amount | Catches innocent people |

**Decision:** use none of these alone. At every hop, track the **least** and the **most** that could be stolen. Use the higher figure for a clear mule and the lower one when in doubt. The formulas are in [old-plan.md](old-plan.md#tracing). When the account held little before, both figures are almost the same.

## Security of AI agents today

- Prompt injection is still first in the OWASP list for LLM applications 2026. Prompts and filters cannot reliably remove it, so consequential actions need authorization outside the model ([CSA, Oct 2026](https://cloudsecurityalliance.org/blog/2026/10/21/the-owasp-top-10-for-llm-applications-2026-what-changed-and-why-it-matters)).
- Once an agent has read untrusted text, that text must not be able to trigger a consequential action ([Simon Willison, 2025](https://simonwillison.net/2025/Jun/13/prompt-injection-design-patterns/)).
- PDFs can carry text that people cannot see. Rendering pages to images before a model reads them lowers the success of attacks ([arXiv 2609.36121](https://arxiv.org/abs/2609.36121)) but does not stop all of them ([arXiv 2611.24231](https://arxiv.org/abs/2611.24231)).

## From lessons to design

| Weakness elsewhere | What we do |
|---|---|
| Money leaves while the case is being checked | Tracing and the first question to the caller start together, at once |
| The trail ends after the first mule | Follow every branch and watch every account that holds stolen money |
| The whole account is frozen | Freeze only the stolen amount |
| Honest shops are caught | Looking for evidence of honesty is a required step before any freeze |
| Freezes are hard to lift | Release is a full workflow of its own |
| Nobody knows why the AI decided | Store evidence, rule, reasons and rejected alternatives for every decision |
| The AI can be tricked into acting | The AI only gives an opinion; code acts |

## Limits of this research

- We do not know how the competition is scored or how other teams approach it.
- We read secondary sources, not the original text, for India's 2026 procedure and the RBI draft.
- Vendors' own performance claims are left out because we could not verify them.
