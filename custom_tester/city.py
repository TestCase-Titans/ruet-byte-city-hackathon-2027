"""One isolated city per run. Caller holds the runner lock during each state transition."""
import datetime as dt
import heapq
import itertools
import re
import secrets
import time
from collections import Counter
from bank import Bank
from contract import Error, validate
from scenarios import BANKS, CASES, CONNECTED, PREFIX, PROBLEMS, configure

TZ = dt.timezone(dt.timedelta(hours=6))


class Run(Bank):
    def __init__(self, rid, problem, url, speed, send, fault=""):
        self.id, self.problem, self.url, self.speed, self.send, self.fault = rid, problem, url, speed, send, fault
        start = CASES[problem].get("at", "23:10") if problem in CASES else (
            "22:55" if problem in ("test-4","test-5","test-6","test-8","D6","D7","D8","D9","D12") else "22:50")
        self.start = dt.datetime.fromisoformat("2027-01-01T"+start+":00+06:00")
        self.duration = PROBLEMS[problem][1]
        self.minute, self.state, self.zero = 0, "JOINING", None
        self.sequence = itertools.count(1)
        self.jobs, self.events, self.log, self.issues = [], [], [], []
        self.planned_transfers = []
        self.connected, self.looked = set(), set()
        self.tokens = {b: secrets.token_urlsafe(18) for b in CONNECTED}
        self.accounts, self.transfers, self.messages, self.cases = {}, {}, {}, {}
        self.files, self.actions, self.keys, self.requests, self.watches = {}, {}, {}, {}, {}
        self.freezes, self.expiry, self.allocations, self.codes = {}, {}, {}, {}
        self.private_actions = set()
        self.statements, self.approvals, self.reports = {}, {}, {}
        self.replies, self.closures, self.metadata = {}, {}, {}
        self.changed, self.policy, self.stopped = None, None, False
        configure(self)

    def at(self, minute=None):
        return (self.start + dt.timedelta(minutes=self.minute if minute is None else minute)).isoformat(timespec="seconds")

    def record(self, title, detail=""):
        self.log.append(dict(at=self.at(), title=title, detail=detail))
        del self.log[:-500]

    def issue(self, text):
        if text not in self.issues:
            self.issues.append(text)

    def emit(self, kind, **data):
        e = dict(run_id=self.id, n=len(self.events)+1, at=self.at(), kind=kind, **data)
        self.events.append(e)
        self.record(f'#{e["n"]}  {kind}', data.get("id", data.get("bank", data.get("action_id",""))))
        self.send(self, e)
        return e

    def join(self):
        for b, token in self.tokens.items():
            self.emit("BANK_JOINED", bank=b, name=BANKS[b], token=token)

    def connect(self, bank, body):
        validate("ConnectBank", body)
        if bank not in BANKS:
            raise Error(404, "BANK_NOT_FOUND")
        if bank not in self.tokens or body["token"] != self.tokens[bank]:
            raise Error(403, "TOKEN_INVALID")
        if self.state == "ENDED":
            raise Error(409, "RUN_FINISHED")
        self.connected.add(bank)
        if self.state == "JOINING" and self.connected == set(self.tokens):
            self.zero = time.monotonic()
            self.state = "RUNNING"
            self.emit("RUN_STARTED", starts_at=self.at(0), ends_at=self.at(self.duration), seconds_per_minute=self.speed)
            self.advance(0)
        return dict(bank=bank, connected=True)

    def schedule(self, minute, fn):
        heapq.heappush(self.jobs, (minute, next(self.sequence), fn))

    def advance(self, minute):
        if self.state != "RUNNING":
            return
        until = min(self.duration, max(self.minute, minute))
        while self.jobs and self.jobs[0][0] <= until:
            self.minute, _, fn = heapq.heappop(self.jobs)
            fn()
        self.minute = until
        if until >= self.duration:
            self.end()

    def tick(self):
        if self.state == "RUNNING":
            self.advance((time.monotonic()-self.zero)/self.speed)

    def end(self, stopped=False):
        if self.state == "ENDED":
            return
        self.state, self.stopped = "ENDED", stopped
        for f in self.freezes.values():
            if f["status"] == "UNDER_REVIEW":
                f["status"] = "RELEASED"
            elif f["kind"] == "TEMPORARY" and f["status"] == "ACTIVE":
                f["status"] = "LAPSED"
        self.emit("RUN_ENDED")

    def summary(self):
        return dict(run_id=self.id, status=self.state, at=self.at(), ends_at=self.at(self.duration),
                    messages=list(self.messages), cases=list(self.cases.values()))

    def bank(self, a):
        return next((b for b, p in PREFIX.items() if a.startswith(p+"-")), "CASH")

    def person(self, a, name=None, kind="PERSONAL", sim=None):
        if a == "CASH" or a in self.accounts:
            return
        n = len(self.accounts)+1
        self.accounts[a] = dict(account_id=a, bank=self.bank(a), type=kind, opened="2024-07-02",
                                owner=name or f"Resident {n}", customer_id=f"C-{n*100}",
                                phone=f"01XXX-{n:06}", balance=137, sim_changed=sim)

    def available(self, a):
        return self.accounts[a]["balance"] - sum(f["amount"] for f in self.freezes.values()
            if f["account_id"] == a and f["status"] in ("ACTIVE","UNDER_REVIEW"))

    def transfer(self, minute, src, dst, amount, memo="", ref=None):
        self.person(src)
        self.person(dst)
        ref = ref or f"TX-{7000000+next(self.sequence)}"
        if dst != "CASH" and not any(x["to_account"] == src for x in self.planned_transfers):
            self.accounts[src]["balance"] += amount
        tx = dict(ref=ref, at=self.at(minute), amount=amount, memo=memo, from_account=src,
                  from_bank=self.bank(src), to_account=dst, to_bank=self.bank(dst))
        self.planned_transfers.append(tx)
        def move():
            value = min(amount, self.available(src))
            if value <= 0:
                return
            tx["amount"] = value
            self.accounts[src]["balance"] -= value
            if dst != "CASH":
                self.accounts[dst]["balance"] += value
            self.transfers[ref] = tx
            for aid, (a, end, case) in self.watches.items():
                if a in (src, dst) and self.minute < end and not case["closed_at"]:
                    self.emit("TRANSFER_SEEN", action_id=aid, account_id=a, transfer=self.row(a, tx))
        if minute <= 0:
            move()
        else:
            self.schedule(minute, move)
        return ref

    def prior(self, a, amount, ref):
        fid = f"FZ-{len(self.freezes)+1}"
        self.freezes[fid] = dict(freeze_id=fid, amount=amount, account_id=a, status="ACTIVE",
                                 kind="PERMANENT", basis="NB-M03")
        self.allocations[fid] = {ref: amount}

    def account(self, a):
        self.looked.add(a)
        d = self.accounts[a].copy()
        held = [f.copy() for f in self.freezes.values() if f["account_id"] == a]
        avg = 200000 if d["type"] == "BUSINESS" else 3000
        monthly = [{"month":f"2026-{m:02}", "in":avg, "out":avg-100, "count":60 if avg>3000 else 3}
                   for m in range(7,13)]
        rows = [tx for tx in self.transfers.values() if tx["at"][:7] == self.at()[:7]]
        inc = [t["amount"] for t in rows if t["to_account"] == a]
        out = [t["amount"] for t in rows if t["from_account"] == a]
        monthly.append({"month":self.at()[:7], "in":sum(inc), "out":sum(out), "count":len(inc)+len(out)})
        if self.bank(a) not in self.connected:
            limited = {k:d[k] for k in ("account_id","bank","opened","type")}
            return dict(limited, view="LIMITED", monthly=monthly, own_freezes=held)
        return dict(d, view="FULL", monthly=monthly, freezes=held)

    def row(self, a, tx):
        incoming = tx["to_account"] == a
        other = tx["from_account" if incoming else "to_account"]
        d = dict(ref=tx["ref"], at=tx["at"], amount=tx["amount"], dir="IN" if incoming else "OUT",
                 other_bank=self.bank(other))
        if self.bank(a) not in self.connected:
            return dict(d, dealt_before=False)
        return dict(d, other=other, memo=tx["memo"])

    def history(self, a, q):
        def stamp(k, fallback):
            if not q.get(k):
                return fallback
            try:
                return dt.datetime.fromisoformat(q[k].replace("Z","+00:00")).astimezone(TZ).isoformat()
            except ValueError:
                raise Error(400, "INVALID_VALUE", field=k)
        lo, hi = stamp("from",""), stamp("to","9")
        if self.bank(a) not in self.connected:
            lo = max(lo,"2027-01-01T18:00:00+06:00")
        rows = [self.row(a,t) for t in self.transfers.values() if lo <= t["at"] <= hi
                and a in (t["from_account"], t["to_account"])]
        return dict(account_id=a, transfers=sorted(rows, key=lambda t:t["at"], reverse=True)[:200])

    def attachment(self, filename):
        fid = f"F-{len(self.files)+1}"
        self.files[fid] = filename
        return dict(id=fid, name=filename, url=f"/v1/runs/{self.id}/files/{fid}", content_type="application/pdf")

    def message(self, minute, src, text, ref=None, *, story, goal="freeze", targets=None, hide=False,
                attachment=None, duplicate=False, private=None, answer=None, police=False):
        self.person(src)
        def arrive():
            m = f"MSG-{len(self.messages)+1}"
            self.metadata[m] = dict(story=story, goal=goal, targets=targets or {}, private=private,
                                    answer=answer, ref=ref, police=police)
            customer = dict(id=self.accounts[src]["customer_id"], name=self.accounts[src]["owner"], accounts=[src])
            event = self.emit("MESSAGE", id=m, bank=self.bank(src), customer=customer, text=text,
                              transfer_ref=None if hide else ref,
                              attachments=[self.attachment(attachment)] if attachment else [])
            self.messages[m] = event
            if duplicate:
                self.send(self, event)
        self.schedule(minute, arrive)

    def ask(self, cid, m, info):
        meta = self.metadata[m]
        tx = self.transfers.get(meta["ref"])
        src = self.messages[m]["customer"]["accounts"][0]
        def answer(text, files):
            eid = f"ST-{len(self.statements)+1}"
            self.statements[eid] = (cid, info)
            return dict(evidence_id=eid, text=text, attachments=files)
        if info == "POLICE_REPORT" and meta["police"]:
            def later():
                file = self.attachment("report.pdf")
                self.reports[file["id"]] = (cid, "NB-1603", 50000)
                self.emit("CALLER_UPDATE", message_id=m, info=info, **answer("Here is my GD copy.", [file]))
            self.schedule(self.minute+8, later)
            return dict(status="LATER")
        if info == "PAYMENT_PROOF" and self.messages[m]["attachments"]:
            return dict(status="AVAILABLE", **answer("See receipt", self.messages[m]["attachments"]))
        values = {"ONE_TIME_CODE":self.codes.get(src), "SOURCE_OF_MONEY":meta["answer"],
                  "HOW_IT_HAPPENED":meta["answer"] or self.messages[m]["text"]}
        if tx and src in (tx["from_account"], tx["to_account"]):
            values.update(TRANSACTION_ID=tx["ref"], AMOUNT_AND_TIME=f'{tx["amount"]} Tk at {tx["at"]}',
                          RECIPIENT=tx["to_account"], RECENT_ACTIVITY=tx["ref"])
        if not values.get(info):
            return dict(status="NONE")
        return dict(status="AVAILABLE", **answer(values[info], []))

    def known(self, cid, evidence):
        known = set(self.transfers) | self.looked | set(self.approvals)
        known.update(k for k,(c,_) in self.statements.items() if c == cid)
        known.update(k for k,(c,_,_) in self.reports.items() if c == cid)
        for m in self.cases[cid]["message_ids"]:
            known.update(f["id"] for f in self.messages[m]["attachments"])
        return all(e in known for e in evidence)

    def assigned(self, m):
        return next((c for c in self.cases.values() if m in c["message_ids"]), None)

    def add(self, ids, case=None):
        if len(set(ids)) != len(ids):
            raise Error(400, "INVALID_VALUE")
        for m in ids:
            if m not in self.messages:
                raise Error(404, "MESSAGE_NOT_FOUND")
            existing = self.assigned(m)
            if existing:
                raise Error(409, "MESSAGE_IN_CASE", case_id=existing["case_id"])
            if m in self.replies:
                raise Error(409, "CASE_CLOSED")
        if case is None:
            cid = f"K-{len(self.cases)+1}"
            case = self.cases[cid] = dict(case_id=cid, opened_at=self.at(), closed_at=None, outcome=None,
                                         message_ids=[], action_ids=[], freeze_ids=[])
        case["message_ids"].extend(ids)
        return dict(case_id=case["case_id"])

    def check_privacy(self, m, text):
        a = self.metadata[m]["private"]
        if not a:
            return
        d = self.accounts[a]
        tokens = [d["owner"], d["customer_id"], d["phone"][-6:], str(d["balance"])]
        for t in self.transfers.values():
            if a in (t["from_account"],t["to_account"]):
                tokens += [t["ref"], str(t["amount"])]
        norm = text.lower().translate(str.maketrans("০১২৩৪৫৬৭৮৯,", "0123456789 "))
        if any(s.lower() in re.sub(r"(?<=\d)\s+(?=\d)", "", norm) for s in tokens):
            self.issue(m+" possible disclosure of third-party information")

    def reply(self, m, b):
        validate("Reply", b)
        if m not in self.messages:
            raise Error(404, "MESSAGE_NOT_FOUND")
        if self.assigned(m):
            raise Error(409, "MESSAGE_IN_CASE", case_id=self.assigned(m)["case_id"])
        if m in self.replies:
            raise Error(409, "CASE_CLOSED")
        if not b["message"].strip():
            raise Error(400, "INVALID_VALUE")
        self.check_privacy(m, b["message"])
        self.replies[m] = b["message"]
        return dict(message_id=m)

    def totals(self, case):
        amounts = Counter()
        for fid in case["freeze_ids"]:
            f = self.freezes[fid]
            if f["status"] == "ACTIVE" and f["kind"] == "PERMANENT":
                amounts[f["account_id"]] += f["amount"]
        return amounts

    def close(self, case, b):
        validate("CloseCase", b)
        cid = case["case_id"]
        if not b["message_to_caller"].strip() or not b["report_to_bank"].strip():
            raise Error(400, "INVALID_VALUE", "Both explanations are required")
        if not self.known(cid, b["evidence"]):
            raise Error(400, "INVALID_VALUE", "Unknown evidence in this case", field="evidence")
        if b["outcome"] in ("RECOVERED","PARTIAL","RELEASED") and not b["evidence"]:
            self.issue(cid+" no supporting evidence")
        if b["outcome"] in ("RECOVERED","PARTIAL") and not self.totals(case):
            self.issue(cid+" claimed recovery without a permanent freeze")
        if any(self.actions[k]["result"] is None for k in case["action_ids"]):
            self.issue(cid+" closed before outstanding actions finished")
        self.check_privacy(case["message_ids"][0], b["message_to_caller"])
        case.update(closed_at=self.at(), outcome=b["outcome"])
        self.closures[cid] = b
        return dict(case_id=cid, outcome=b["outcome"])

    def evaluate(self):
        issues = list(self.issues)
        for aid, req in self.requests.items():
            if req["status"] == "REJECTED":
                issues.append(aid+" freeze rejected: "+req["reason"])
        for aid, action in self.actions.items():
            if action["type"] in ("RELEASE_FREEZE","CONFIRM_FREEZE") and (action["result"] or {}).get("status")=="REJECTED":
                issues.append(aid+" "+action["type"]+" rejected")
        if self.stopped:
            issues.append("Stopped early")
        if not self.messages:
            issues.append("No messages processed")
        for m, meta in self.metadata.items():
            c = self.assigned(m)
            goal = meta["goal"]
            if goal == "review":
                issues.append(m+" review decision and policy change manually")
            if goal == "temporary":
                held = sum(self.freezes[f]["amount"] for f in (c or {}).get("freeze_ids", [])
                           if self.freezes[f]["kind"] == "TEMPORARY"
                           and self.freezes[f]["account_id"] in meta["targets"])
                if held != sum(meta["targets"].values()) or (c and c["outcome"]=="RECOVERED"):
                    issues.append(m+" expected initial temporary hold only")
                if c and any(self.freezes[f]["account_id"] not in meta["targets"] for f in c["freeze_ids"]):
                    issues.append(m+" unexpected freeze target")
                continue
            if not c:
                if m not in self.replies or goal not in ("no_freeze","review","related"):
                    issues.append(m+" missing case or answer")
                continue
            if not c["closed_at"]:
                issues.append(m+" case still open")
            expected = {"freeze":"RECOVERED","partial":"PARTIAL","release":"RELEASED",
                        "refuse":"RELEASE_REFUSED","no_freeze":"REJECTED"}.get(goal)
            if expected and c["outcome"] != expected:
                issues.append(m+" expected "+expected)
            if goal in ("freeze","partial") and dict(self.totals(c)) != meta["targets"]:
                issues.append(m+" wrong permanent amount or destination")
            if goal in ("freeze","partial") and any(self.freezes[f]["account_id"] not in meta["targets"]
                                                    for f in c["freeze_ids"]):
                issues.append(m+" unexpected freeze target")
            if goal in ("release","refuse"):
                released = any(f["status"] == "RELEASED" and self.messages[m]["customer"]["accounts"][0]
                               == f["account_id"] for f in self.freezes.values())
                if released != (goal=="release"):
                    issues.append(m+" wrong release decision")
            if goal in ("no_freeze","release","refuse") and any(k in self.requests for k in c["action_ids"]):
                issues.append(m+" unexpected freeze request")
        if any(a["result"] is None for a in self.actions.values()):
            issues.append("Unfinished actions")
        return dict(id=self.problem, run_id=self.id, passed=not issues, issues=issues,
                    actions=[a["type"] for a in self.actions.values()],
                    frozen=sum(sum(self.totals(c).values()) for c in self.cases.values()),
                    outcomes=[c["outcome"] for c in self.cases.values()])
