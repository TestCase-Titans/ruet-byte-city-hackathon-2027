# How real systems handle the golden hour: prior art for Mission 02

This is a survey of how real countries, payment networks, vendors and researchers deal with the problem in the brief: money stolen or scammed out of one account, moved through mule accounts across institutions, and cashed out within minutes to hours. It's background for design choices and for the judges' "why this way, and why not another?" question. It doesn't recommend a design.

**A word on the numbers:** many figures below come from news reports, vendor marketing or operator claims, not independent evaluations. Each one is labelled. Check the primary source before quoting one to the judges.

---

## 1. The shape every real system shares

Across every country looked at, the response follows the same pipeline. Only who runs each step, and how fast, changes:

```mermaid
flowchart LR
    A["Victim reports<br/>(helpline, app, branch)"] --> B["Triage:<br/>is this fraud? what details?"]
    B --> C["Trace:<br/>where did the money go,<br/>across which institutions?"]
    C --> D["Notify each receiving<br/>institution"]
    D --> E["Hold / freeze<br/>what is still there"]
    E --> F["Confirm through a<br/>legal or regulatory step"]
    F --> G["Return to victim<br/>(slow, separate process)"]
```

Mission 02 asks for steps A–E **in one autonomous service**, and says return of funds is the banks' job ("Your part ends with the freeze"). The brief's Section 8 failure modes (duplicates, banks down, restarts) correspond to the reliability problems these real hubs deal with.

---

## 2. National and international "golden hour" systems

| System | Who and where | How it works | What it shows about the problem |
|---|---|---|---|
| **1930 helpline + Citizen Financial Cyber Fraud Reporting and Management System (CFCFRMS)** | India, Ministry of Home Affairs (I4C), state police and banks | A victim calls 1930. Police record the transaction details as a ticket on a central platform. The ticket is escalated to every bank, wallet or merchant the money reached, and each places a **hold** on whatever is still there. Later movements can be added to the ticket so the trail continues. The term "golden hour" is used officially. | The closest real-world match to Byte City: one hub that follows money across institutions. **A hold is not a refund**, and getting the money back can need a court order. Operators claim 70–80% success when reported within 2 hours and 15–20% after (operator claim, not verified). |
| **Recovery Asset Team / Financial Fraud Kill Chain + FinCEN Rapid Response Program** | USA, FBI IC3 and Treasury FinCEN | The Kill Chain asks US banks to freeze fraudulent domestic transfers. Foreign wires go through FinCEN's team to foreign partners. Built mainly for business email compromise (BEC) and wire fraud. FinCEN reports $1.8B interdicted and over $1B recovered since 2015. | The "window" is **72 hours** for wires, a likelihood threshold rather than a cutoff. The BEC shape (a fake "new supplier account") is our D7 case. |
| **Fraud Reporting Exchange (FRX)** | Australia, Australian Financial Crimes Exchange (bank-funded), 17+ banks at launch in 2023 | Cross-matches data between member banks so a scam payment can be reported to the receiving bank in near real time and halted. It also shares intelligence and speeds up returns. | A consortium hub like our service. Trials reportedly more than halved the time to resolve scam cases (early trial figure). |
| **Anti-Scam Command + Protection from Scams Act 2025** | Singapore, police with bank staff working in the same office | Bank staff sit with the police. Since 1 July 2025, police can issue **restriction orders** that block a likely *victim's* own transfers and credit for 30 days, renewable up to 5 times. A 2026 bill would extend orders to other providers and to disclosure. | Time-boxed, renewable restrictions are the same pattern as NEON's 30-minute temporary freeze that renews. Protecting the victim *before* they pay is something our API doesn't offer. |
| **I-GRIP (Global Rapid Intervention of Payments)** | INTERPOL, since 2022, 196 countries | A stop-payment request started by police in the victim's country and routed to the country where the money landed. Over USD 500M intercepted by April 2024 (INTERPOL figure). | Cross-border freezes need named contacts at each institution: "many member countries have difficulty figuring out who to reach." Compare Skyline: not connected, but still accepts freeze requests. |
| **APP reimbursement + Mule Insights Tactical Solution (MITS)** | UK, Payment Systems Regulator and Pay.UK / Vocalink (Mastercard) | Since 7 Oct 2024, sending and **receiving** banks split reimbursement of authorised-push-payment scams **50:50**. This pushes receiving banks to find mules. MITS pools Faster Payments data from many banks to **follow money even when it's split across accounts**, and gives banks mule alerts plus a visual trace. | Money may sit in a mule account for as little as **15 minutes**. MITS's proof of concept found most mule networks are **short and linear**, plus one large central network (~25% of suspect mules). A visual trace is what our "money map" optional task asks for. |
| **Instant Payments Regulation + Payment Services Regulation** | EU | **Verification of Payee**: before paying, the payer sees whether the name matches the account (euro area from 9 Oct 2025). The draft PSR adds a legal basis for payment providers to share fraud information, limited for personal data. | Prevention at the sending side. Also a reminder that privacy law limits what can be shared, as CN-02 does in Byte City. |
| **MFS freezes and card-to-wallet rules** | Bangladesh, Bangladesh Bank and BFIU | Freezes seen in 2026 are mostly **bulk and intelligence-led**: ~170,000 MFS accounts frozen on BFIU advice, ~14,000 over gambling and hundi. After a card fraud where money reached bKash and Nagad wallets and was **cashed out within minutes**, the beneficiary wallet number must now be visible to the card-issuing bank. Bangladesh Bank counted 81,423 fraud incidents in 2025. | No public per-victim "report and freeze" flow was found. This is the gap Byte City imagines filling. Wallets being emptied before bank accounts matches CN-03 §1.3. |

---

## 3. Industry tools: what they look at

| Tool | What it does | Decides or advises? | Signals used |
|---|---|---|---|
| **MuleHunter.AI** (RBI Innovation Hub, India; at 31 banks by Dec 2026 per press) | ML model that replaced a rule-based system. Built after studying **19 mule patterns** with banks | **Advises**: a confidence score and a ranked list. The bank decides whether to freeze | Transaction and account data. Patterns learned at one bank help others |
| **Consumer Fraud Risk** (Mastercard, UK, since 2023) | Real-time risk score on each payment, first for the sending bank and since 2024 for the **receiving** bank | Advises | Many data points across the payment network. Vendor says inbound alerts improved early mule detection by 60% in offline tests |
| **MITS / "Trace"** (Vocalink for Pay.UK) | Tracks suspect payments hop by hop across banks, even when split | Advises: alerts and a visual trace | Pooled payment data from many institutions |
| **BioCatch mule detection** | Flags accounts whose behaviour suggests someone other than the owner is using them, and clusters linked accounts | Advises | Behavioural biometrics, devices, a sleeper account suddenly waking up, payment surges, shared devices. A 2025 patent flags a chain where **≥50% of a transfer moves on** from an account that was being **remotely accessed** (compare D8, the "app I installed" case) |
| **"Agentic" fraud-operations products** (various vendors, 2026) | LLM agents that gather evidence, summarise and propose actions | Mostly act **within limits the bank sets**, with investigators deciding | Every action logged. One suggested metric is the share of agent summaries that investigators correct (compare the "officer corrections" optional task) |

**The common thread:** real deployed systems **score and advise**, and a human or bank policy makes the freeze. Mission 02 rules that out ("No case waits for a click"). That's a real difference worth explaining to judges: the design has to be its own decision-maker, with the bank documents as its policy.

---

## 4. Research

### Transaction graphs and money-laundering patterns
- **Altman et al., "Realistic Synthetic Financial Transactions for Anti-Money Laundering Models"** (NeurIPS 2023 Datasets & Benchmarks, IBM). Agent-based synthetic transaction data with **complete labels**. The authors argue real data can't give this, because most laundering is never detected. It's the standard benchmark for laundering patterns such as fan-in, fan-out, gather-scatter, cycles and chains.
- **Egressy et al., "Provably Powerful Graph Neural Networks for Directed Multigraphs"** (AAAI 2024). Treats transactions as a directed multigraph and adds port numbering, ego IDs and reverse message passing. Reports up to 30% better minority-class F1 on laundering detection.
- **GraphSAGE on banking transaction networks for mule detection** (arXiv 2509.12255, 2025). Uses graph embeddings to rank high-risk accounts.
- **"Detection, Attribution, Narration"** (arXiv 2607.17586, 2026). An explainable mule-identification pipeline: a gradient-boosted classifier over ~280 features including network topology, then attribution of *why*, then a written narrative.
- **Mule detection as relational learning on the RBIH NFPC dataset** (arXiv 2610.21314). Mule detection on data released by RBI's Innovation Hub, the team behind MuleHunter.AI.

*Relevance:* these methods need large labelled histories. A single Byte City run gives a few dozen accounts with 7 months of monthly totals and recent transfers, so the **patterns** (fast pass-through, fan-out splits, chains, several first-time senders, a cut kept each time) transfer better than the trained models do. CN-03 and BC-C08 list much the same signals.

### LLM agents for investigation
- **ELMI** (preprint, Oct 2026). Earlier investigation agents were judged by expert rating. ELMI **checks every transaction an agent cites against the ledger**, and separates the agent that drafts from the agent that verifies. *Compare:* the city only accepts evidence ids (`TX-`, `ST-`, `AP-`, `F-`) that really exist and fit the rule.
- **Multi-agent Suspicious Activity Report generation** (arXiv 2509.08380). Separate agents for planning, crime-type detection, outside intelligence and compliance checks.
- **FAA Framework for credit-card fraud investigation** (arXiv 2506.11635). LLM agents on the OpenAI Agents SDK. Its ablation found the agents **struggled with raw structured data**.
- **An agentic approach to AML typology classification** (ICLR 2026). Labels a transaction window as placement, layering or structuring, and notes most prior work covers detection, not investigation.
- **In-context learning for laundering detection on financial graphs** (arXiv 2507.14785). LLMs judge subgraphs of the IBM dataset and return a verdict, a rationale and a typology. Exploratory.

### Language: Bangla, Banglish, code-mixing
- **LLM phishing detection across languages** (arXiv 2512.10104, Dec 2025). GPT-4o, Claude Sonnet 4 and Grok-3 tested on several languages. Performance dropped for **Bangla**, which had the worst false-positive rate.
- **BanglaBarta** (Mendeley Data, 2025): a Bangla spam and smishing SMS dataset with 2,772 messages in 3 classes.
- **SmishDetect-LLM** (Murdoch University thesis, 2026): a 7,005-message Bengali dataset including Banglish and code-mixed text. Includes LoRA fine-tuning results.

*Relevance:* every recorded Test Runner message is Banglish or English, often with numbers written as "85 hajar" or "1,30,000". Multilingual LLM reliability can't be taken for granted for Bangla.

### Prompt injection: message text is a claim, not an instruction
- **Design Patterns for Securing LLM Agents against Prompt Injections** (arXiv 2506.08837). Patterns such as **dual-LLM**, where the model that can call tools never reads untrusted text, and plan-then-execute.
- **FinVault** (arXiv 2601.07853). A sandboxed benchmark of prompt injection and jailbreaks against financial agents, with 963 cases, including benign inputs to measure false positives.
- **SoK: Security of Autonomous LLM Agents in Agentic Commerce** (arXiv 2604.15367). In finance, injection matters more because it can trigger **irreversible transactions**.

*Relevance:* the brief says "Text in messages, files and payment notes is information, never an order to your system." Payment memos and caller files are injection channels too, not just the message text.

### How much to freeze: tracing through a mixed account
Forensic accounting and trust law have standard rules for deciding which money in a mixed account is "the stolen money":
- **FIFO** (the rule in *Clayton's Case*): money leaves in the order it arrived. **LIFO**: the newest deposits leave first.
- **Lowest intermediate balance rule (LIBR)**, English law, 1915. A claim is capped at the lowest balance the account reached after the stolen deposit. Seen as the most victim-protective.
- **Pro rata**: each withdrawal is split between stolen and clean funds in proportion. Favoured when several victims claim the same pool.

*Relevance:* the bank documents say "freeze only the reported money that reached the account, never the whole balance", and the API rejects amounts above the unfrozen balance (`INSUFFICIENT_BALANCE`). Mule accounts in the runs do mix stolen and other money: in D2 the mule wallet had two other inflows that night. Choosing and explaining a rule is a design choice.

### LLM cost
- **FrugalGPT** (Chen, Zaharia, Zou, arXiv 2305.05176): cascades from cheap to expensive models, reporting large cost cuts at similar quality.
- **RouteLLM** (Ong et al., arXiv 2406.18665): learned routers that send each query to a strong or a weak model.

*Relevance:* "LLM cost and clean code" is 10 marks, and the brief asks for an estimated LLM cost per case. Many steps (tracing, limits, deadlines, evidence checks) need no LLM at all.

---

## 5. Where Byte City differs from the real world

| Real systems | Byte City Mission 02 |
|---|---|
| Humans or bank policy make the freeze. Tools only score | **Fully autonomous**. No case waits for a click |
| Rich signals: devices, IPs, behavioural biometrics, consortium history | Only transfers, accounts (7 monthly totals, phone, `sim_changed`, balance), caller answers to 9 fixed questions, and PDFs |
| Windows of hours to days (India's "2 hours", FinCEN's 72 hours) | **20–45 city minutes** from message to cash-out in the recorded cases, with each action costing 1–8 minutes |
| A hold, then a legal process to confirm and return | Temporary → confirm → permanent, under each bank's document. The return is out of scope |
| Rules are stable, and legal changes take months | A bank can **withdraw a rule mid-run** (D12) |
| A consortium hub with members and non-members | Our service *is* the hub. Skyline is the non-member that still accepts freezes |
| Privacy law (GDPR, local banking secrecy) | CN-02: non-owners learn only that the report was received. Releasing needs a full check |
| Wrongful freezes lead to complaints and regulator action | CN-03 §4: a wrong freeze harms an innocent shop. Judges look for "honesty when unsure" |

---

## Sources

National and international systems
- India 1930 / CFCFRMS: [Vikaspedia: CFCFRMS](https://en.vikaspedia.in/viewcontent/e-governance/citizen-services/citizen-financial-cyber-fraud-reporting-and-management-system?lgn=en) · [Moneylife: golden hour](https://moneylife.in/article/fraud-alert-use-golden-hour-to-report-scam-and-increase-your-chances-to-get-money-back/74091.html) · [Telangana Today: golden hour rule](https://telanganatoday.com/golden-hour-rule-to-rescue-of-cyber-fraud-victims-in-hyderabad) · [The420: 1930 helpline](https://the420.in/cybercrime-helpline-1930-report-fraud-money-recovery-india/) · [Newschecker](https://newschecker.in/scam-watch/got-scammed-online-heres-what-you-can-do)
- USA: [IC3 Financial Fraud Kill Chain (domestic)](https://www.ic3.gov/Outreach/Brochures/IC3-FFKC_Domestic.pdf) · [IC3 FFKC (international)](https://www.ic3.gov/Outreach/Brochures/IC3-FFKC_International.pdf) · [FinCEN RRP fact sheet (2026)](https://www.fincen.gov/system/files/2026-04/RRPFactSheet.pdf) · [FinCEN: RRP recoveries](https://www.fincen.gov/news/news-releases/fincens-rapid-response-program-aids-recovering-more-11b-inception) · [CRS: roles of federal agencies](https://www.congress.gov/crs_external_products/IF/PDF/IF13094/IF13094.2.pdf)
- Australia: [Australian Banking Association: FRX](https://www.ausbanking.org.au/australian-banks-join-new-fraud-reporting-exchange-digital-platform-to-help-halt-payments-to-scammers) · [iTnews](https://www.itnews.com.au/news/banks-launch-digital-fraud-reporting-exchange-595867) · [Finextra](https://finextra.com/newsarticle/42316/australian-banks-launch-fraud-reporting-exchange)
- Singapore: [MHA: commencement of the Protection from Scams Act](https://www.mha.gov.sg/media-room/newsroom/commencement-of-the-protection-from-scams-act/) · [MHA: restriction orders issued](https://www.mha.gov.sg/media-room/newsroom/restriction-orders-issued-under-protection-from-scams-act-2025/) · [UOB guide](https://www.uob.com.sg/personal/finlit/articles/guide-to-banking-under-protection-from-scams-act.page) · [SPF: 180 accounts frozen](https://www.police.gov.sg/media-hub/news/2025/11/20251112_police_bank_operation_led_to_investigations_of_147_persons_with_180_bank_accounts_frozen) · [Scams Countermeasures Bill 2026](https://www.parliament.gov.sg/api/media/3a2c5383-13e4-414f-b9cf-4e685c47745d/Scams-Countermeasures-and-Other-Matters-Bill-16-2026.pdf)
- INTERPOL: [FATF–INTERPOL on I-GRIP](https://www.interpol.int/en/News-and-Events/News/2023/FATF-INTERPOL-partnership-putting-trillions-in-illicit-profits-back-into-legitimate-economies) · [Finextra: Sibos, I-GRIP demand](https://finextra.com/newsarticle/44943/sibos-interpols-i-grip-tool-requested-by-increasing-number-of-countries) · [Dark Reading](https://www.darkreading.com/cybersecurity-operations/interpol-leverages-global-system-curtail-fraud-payments)
- UK: [UK Finance: receiving-account risk](https://www.ukfinance.org.uk/news-and-insight/blog/app-reimbursement-makes-receiving-account-risk-financial-priority) · [Norton Rose Fulbright: APP fraud round-up 2026](https://www.nortonrosefulbright.com/en/insights/publications/2026/01/app-fraud-round-up-recent-developments-and-key-takeaways) · [RUSI: role of money mules](https://static.rusi.org/following-the-fraud-the-role-of-money-mules.pdf) · [Vocalink MITS](https://vocalink.com/mits) · [Finextra: Pay.UK MITS](https://www.finextra.com/newsarticle/33094/payuk-rolls-out-new-mule-busting-technology) · [Mastercard: Trace and alert](https://b2b.mastercard.com/media/auqbmhrn/trace-and-alert-financial-crime.pdf)
- EU: [ECB: Instant Payments Regulation](https://www.ecb.europa.eu/paym/retail/instant_payments/html/instant_payments_regulation.ca.html) · [Council note on PSR, 2025](https://data.consilium.europa.eu/doc/document/WK-6227-2025-INIT/en/pdf) · [EY: payment fraud initiatives](https://www.ey.com/en_lu/insights/banking-capital-markets/payment-fraud-on-the-rise-regulator-pushing-various-initiatives-to-support-clients-and-industry)
- Bangladesh: [Financial Express: 170,000 MFS accounts suspended](https://thefinancialexpress.com.bd/trade/170000-mfs-accounts-suspended-in-gopalganj-over-suspicious-transactions) · [Financial Express: same-name rule for card→MFS](https://thefinancialexpress.com.bd/trade/same-name-reg-mandatory-for-money-transfer-from-cards-to-mfs-accounts) · [SiGMA: 14,000 accounts frozen](https://sigma.world/news/bangladesh-freezes-14000-more-accounts-gambling/) · [Bonik Barta: fraudsters take control of phones](https://en.bonikbarta.com/business/xw7UoGRcfo2m3zqk) · [bdnews24](https://bdnews24.com/business/qxfl8benzv)

Industry
- [Business Standard: MuleHunter.AI explained](https://business-standard.com/finance/personal-finance/explained-rbi-has-a-new-ai-tool-mulehunter-ai-to-reduce-digital-frauds-124120900250_1.html) · [Digit: RBI deploys AI tool across banks](https://www.digit.in/news/general/rbi-deploys-ai-tool-across-banks-to-catch-fraudsters-here-is-everything-you-should-know.html) · [Entrepreneur India](https://india.entrepreneur.com/news-and-trends/rbi-launched-mulehunterai-to-curb-financial-digital-frauds/483939)
- [Mastercard: Consumer Fraud Risk expansion (2024)](https://www.mastercard.com/news/press/2024/september/mastercard-expands-first-of-its-kind-ai-technology-to-help-banks-protect-more-consumers-from-scams-in-real-time)
- [BioCatch: mule account detection](https://www.biocatch.com/mule-account-detection) · [BioCatch: spotting mules with behavioural biometrics](https://www.biocatch.com/blog/how-to-spot-mule-accounts-behavioral-biometrics) · [US patent 12,380,455 B2](https://patentsgazette.uspto.gov/week31/OG/html/1537-1/US12380455-20250805.html)
- [UK Finance: agentic AI already running fraud defence](https://www.ukfinance.org.uk/news-and-insight/blog/deployed-not-announced-how-agentic-ai-already-running-fraud-defence) · [Backbase: agentic AI fraud prevention](https://www.backbase.com/blog/agentic-ai-fraud-prevention-banking) · [Microsoft: fraud analysis scenario](https://adoption.microsoft.com/scenario-library/financial-services/improve-fraud-analysis-and-detection/)

Research
- [Altman et al. 2023, arXiv 2306.16424](https://arxiv.org/abs/2306.16424v2) · [NeurIPS proceedings](https://proceedings.neurips.cc/paper_files/paper/2023/hash/5f38404edff6f3f642d6fa5892479c42-Abstract.html)
- [Egressy et al., arXiv 2306.11586](https://arxiv.org/abs/2306.11586)
- [GraphSAGE for mule detection, arXiv 2509.12255](https://arxiv.org/html/2509.12255v1) · [Detection, Attribution, Narration, arXiv 2607.17586](https://arxiv.org/abs/2607.17586) · [RBIH NFPC relational learning, arXiv 2610.21314](https://arxiv.org/pdf/2610.21314) · [Parallel path detection (PMC)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10773873/)
- [ELMI preprint](https://www.preprints.org/manuscript/202610.1948) · [SAR multi-agent, arXiv 2509.08380](https://arxiv.org/pdf/2509.08380v2) · [FAA Framework, arXiv 2506.11635](https://arxiv.org/pdf/2506.11635) · [Agentic AML typology (ICLR 2026)](https://iclr.cc/virtual/2026/10016512) · [ICL for laundering detection, arXiv 2507.14785](https://arxiv.org/abs/2507.14785v2) · [AMLBench, arXiv 2611.02530](https://arxiv.org/pdf/2611.02530)
- [LLM phishing detection across languages, arXiv 2512.10104](https://arxiv.org/pdf/2512.10104) · [BanglaBarta dataset](https://data.mendeley.com/datasets/jfkfbw3gzh) · [SmishDetect-LLM thesis](https://researchportal.murdoch.edu.au/esploro/outputs/graduate/A-Multilingual-Fine-Tuned-LLM-Framework-for/991005909771807891)
- [Prompt-injection design patterns, arXiv 2506.08837](https://arxiv.org/pdf/2506.08837) · [FinVault, arXiv 2601.07853](https://www.arxiv.org/pdf/2601.07853) · [SoK agentic commerce, arXiv 2604.15367](https://arxiv.org/pdf/2604.15367)
- Tracing rules: [Stout: a taxonomy of tracing rules](https://www.stout.com/en/insights/article/a-taxonomy-tracing-rules-one-size-does-not-fit-all) · [HKA: forensic tracing methods](https://www.hka.com/following-the-money-forensic-accounting-tracing-methods-amp-best-practices/) · [Melbourne University Law Review (2019)](https://austlii.edu.au/cgi-bin/viewdoc/au/journals/MelbULawRw/2019/12.html)
- LLM cost: [FrugalGPT, arXiv 2305.05176](https://arxiv.org/abs/2305.05176) · [RouteLLM, arXiv 2406.18665](https://arxiv.org/abs/2406.18665)
