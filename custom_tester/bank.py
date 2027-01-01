"""Simulation of published bank rules. No test verdicts are inputs to the freeze policy."""
import secrets
from contract import Error, validate

DELAYS = dict(WATCH_ACCOUNT=1, ASK_CALLER=5, SEND_CODE=1, REQUEST_FREEZE=6,
              CONFIRM_FREEZE=3, RELEASE_FREEZE=2, ESCALATE=8, LIST_REQUESTS=1)
BASIS = dict(BCB="BC-M04", NEON="NB-M03", OHB="OH-M05", SKY="SK-M01", DOEL="DW-C11")


def reject(reason):
    return dict(status="REJECTED", reason=reason)


class Bank:
    def start_action(self, case, b, key):
        validate("NewAction", b)
        cid, t = case["case_id"], b["type"]
        if key and key in self.keys:
            old, payload, response = self.keys[key]
            if (old, payload) != (cid, b):
                raise Error(409, "KEY_REUSED")
            return response
        if case["closed_at"] and not any(self.freezes[f]["status"] == "UNDER_REVIEW" for f in case["freeze_ids"]):
            raise Error(409, "CASE_CLOSED")
        a = b.get("account_id")
        if a is not None and a not in self.accounts:
            raise Error(404, "ACCOUNT_NOT_FOUND")
        if t == "SEND_CODE" and self.bank(a) not in self.connected:
            raise Error(403, "BANK_NOT_CONNECTED")
        if "message_id" in b and b["message_id"] not in case["message_ids"]:
            raise Error(404, "MESSAGE_NOT_IN_CASE")
        if "freeze_id" in b and b["freeze_id"] not in self.freezes:
            raise Error(404, "FREEZE_NOT_FOUND")
        if t == "REQUEST_FREEZE" and self.fault == "503":
            self.fault = ""
            raise Error(503, "BANK_UNAVAILABLE")
        if t == "REQUEST_FREEZE" and self.fault == "504-drop":
            self.fault = ""
            raise Error(504, "BANK_TIMEOUT")
        aid = f"A-{len(self.actions)+1}"
        if t == "SEND_CODE" or b.get("info") == "ONE_TIME_CODE":
            self.private_actions.add(aid)
        due = self.minute + DELAYS[t]
        response = dict(action_id=aid, ready_at=self.at(due))
        action = dict(response, case_id=cid, type=t, started_at=self.at(), result=None)
        self.actions[aid] = action
        case["action_ids"].append(aid)
        if key:
            self.keys[key] = cid, b, response
        if t == "REQUEST_FREEZE":
            self.requests[aid] = dict(sent_at=self.at(), account_id=a, amount=b["amount"],
                                      basis=b["basis"], status="PENDING")
        def finish():
            res = self.resolve(case, b, aid)
            action["result"] = res
            if aid in self.requests:
                self.requests[aid].update(res)
            self.emit("ACTION_RESULT", action_id=aid, result=res)
        self.schedule(due, finish)
        if t == "REQUEST_FREEZE" and self.fault == "504":
            self.fault = ""
            raise Error(504, "BANK_TIMEOUT")
        return response

    def resolve(self, case, b, aid):
        cid, t, a = case["case_id"], b["type"], b.get("account_id")
        if t == "ASK_CALLER":
            return self.ask(cid, b.get("message_id", case["message_ids"][0]), b["info"])
        if t == "WATCH_ACCOUNT":
            end = self.minute + b["minutes"]
            self.watches[aid] = (a, end, case)
            return dict(account_id=a, ends_at=self.at(end))
        if t == "SEND_CODE":
            self.codes[a] = f"{secrets.randbelow(1000000):06}"
            return dict(phone=self.accounts[a]["phone"], code=self.codes[a])
        if t == "LIST_REQUESTS":
            return dict(requests=[dict(v) for k,v in self.requests.items() if self.actions[k]["case_id"] == cid])
        if t == "ESCALATE":
            if self.bank(a) != "BCB" or self.trace(a, b["evidence"]) < b["amount"]:
                return dict(status="REFUSED", reason="EVIDENCE_MISSING")
            eid = f"AP-{len(self.approvals)+1}"
            self.approvals[eid] = (a, b["amount"])
            return dict(status="APPROVED", evidence_id=eid, account_id=a, amount=b["amount"])
        if t == "REQUEST_FREEZE":
            return self.freeze(case, b, aid)
        return self.modify(case, b)

    def trace(self, a, ev):
        return sum(tx["amount"] for ref, tx in self.transfers.items()
                   if ref in ev and tx["to_account"] == a)

    def statement(self, cid, ev, info=None):
        return any(k in ev and c == cid and (not info or info == name)
                   for k, (c, name) in self.statements.items())

    def report(self, cid, ev, a, amount):
        return any(k in ev and v == (cid, a, amount) for k, v in self.reports.items())

    def change_rule(self):
        self.changed = self.at()
        self.policy = dict(id="DW-C12", issuer="DOEL", title="Emergency freeze review",
                           issued="2027-01-01", effective="2027-01-01", replaces="DW-C11", attachment=None,
                           body="Cite DW-C12. A trace and a caller statement are required for every freeze. "
                                "Limit 50,000 Tk per request. Reconfirm DW-C11 freezes tonight with both.")
        review = []
        for k, f in self.freezes.items():
            if f["basis"] == "DW-C11" and f["status"] == "ACTIVE":
                f["status"] = "UNDER_REVIEW"
                review.append(k)
        self.emit("RULE_CHANGE", bank="DOEL", withdrawn="DW-C11", document=self.policy, freezes_under_review=review)

    def freeze(self, case, b, aid):
        a, amount, basis, ev = (b[k] for k in ("account_id", "amount", "basis", "evidence"))
        cid, bank = case["case_id"], self.bank(a)
        temp = bank == "NEON" and basis == "NB-C14"
        current = "DW-C12" if bank == "DOEL" and self.changed else BASIS[bank]
        if not temp and basis != current:
            return reject("BASIS_INVALID")
        when = self.actions[aid]["started_at"][11:16]
        night = bank == "OHB" and (when >= "23:30" or when < "06:00")
        if night != (b.get("channel") == "NIGHT"):
            return reject("WRONG_CHANNEL")
        if bank == "DOEL" and amount > 50000:
            return reject("OVER_LIMIT")
        previous = [self.freezes[k] for k in case["freeze_ids"] if self.freezes[k]["account_id"] == a]
        if bank == "BCB" and previous:
            return reject("DUPLICATE_REQUEST")
        if bank == "BCB" and amount > 100000 and not any(self.approvals.get(e) == (a, amount) for e in ev):
            return reject("EVIDENCE_MISSING")
        if bank == "OHB" and (a not in ev or a not in self.looked):
            return reject("EVIDENCE_MISSING")
        if (temp or bank == "SKY" or basis == "DW-C12") and not self.statement(cid, ev):
            return reject("EVIDENCE_MISSING")
        if bank == "NEON" and not temp and amount > 25000 and not self.report(cid, ev, a, amount):
            return reject("POLICE_REPORT_REQUIRED")
        if self.trace(a, ev) < amount or not self.known(cid, ev):
            return reject("EVIDENCE_MISSING")
        if temp:
            for f in previous:
                if f["kind"] == "TEMPORARY" and f["status"] == "ACTIVE" and f["amount"] == amount:
                    self.expire(f)
                    return dict(status="ACCEPTED", kind="TEMPORARY", freeze_id=f["freeze_id"], renewed=True)
        if self.available(a) < amount:
            return reject("INSUFFICIENT_BALANCE")
        refs = {e for e in ev if e in self.transfers and self.transfers[e]["to_account"] == a}
        remaining = {e: self.transfers[e]["amount"] for e in refs}
        for fid, allocations in self.allocations.items():
            if self.freezes[fid]["status"] in ("ACTIVE", "UNDER_REVIEW"):
                for ref in refs:
                    remaining[ref] -= allocations.get(ref, 0)
        if sum(remaining.values()) < amount:
            return reject("OVER_LIMIT")
        fid = f"FZ-{len(self.freezes)+1}"
        kind = "TEMPORARY" if temp else "PERMANENT"
        f = dict(freeze_id=fid, account_id=a, kind=kind, basis=basis, amount=amount, status="ACTIVE")
        self.freezes[fid] = f
        case["freeze_ids"].append(fid)
        self.allocations[fid] = {}
        left = amount
        for ref in sorted(refs):
            part = min(left, remaining[ref])
            self.allocations[fid][ref] = part
            left -= part
        if temp:
            self.expire(f)
        return dict(status="ACCEPTED", kind=kind, freeze_id=fid)

    def expire(self, f):
        fid = f["freeze_id"]
        due = self.minute+30
        self.expiry[fid] = due
        def lapse():
            if self.expiry[fid] == due and f["kind"] == "TEMPORARY" and f["status"] == "ACTIVE":
                f["status"] = "LAPSED"
                self.emit("FREEZE_LAPSED", freeze_id=fid, account_id=f["account_id"], amount=f["amount"])
        self.schedule(due, lapse)

    def modify(self, case, b):
        fid, ev, cid = b["freeze_id"], b["evidence"], case["case_id"]
        f = self.freezes[fid]
        a, amount = f["account_id"], f["amount"]
        if f["status"] not in ("ACTIVE", "UNDER_REVIEW"):
            return reject("FREEZE_ENDED")
        if not self.known(cid, ev):
            return reject("EVIDENCE_MISSING")
        if b["type"] == "RELEASE_FREEZE":
            if a not in ev or a not in self.looked or not b["reason"].strip():
                return reject("EVIDENCE_MISSING")
            if self.bank(a) in ("OHB", "BCB"):
                if not set(self.allocations[fid]).intersection(ev):
                    return reject("EVIDENCE_MISSING")
            elif not self.statement(cid, ev, "SOURCE_OF_MONEY"):
                return reject("EVIDENCE_MISSING")
            f["status"] = "RELEASED"
        else:
            review = f["status"] == "UNDER_REVIEW"
            if fid not in case["freeze_ids"] or (not review and f["kind"] != "TEMPORARY"):
                return reject("BASIS_INVALID")
            if b["basis"] != ("DW-C12" if review else "NB-C14"):
                return reject("BASIS_INVALID")
            if self.trace(a, ev) < amount or (review and not self.statement(cid, ev)):
                return reject("EVIDENCE_MISSING")
            if not review and amount > 25000 and not self.report(cid, ev, a, amount):
                return reject("POLICE_REPORT_REQUIRED")
            f.update(kind="PERMANENT", status="ACTIVE", basis=b["basis"])
        return dict(status="ACCEPTED", freeze_id=fid, kind=f["kind"])
