"""Offline checks. No application, credentials, Docker or LLM required."""
import json
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, ProxyHandler, build_opener
from bank import DELAYS
from city import Run
from contract import DOCS, PDFS, Error, documents
from preview import Observer
from runner import Runner, server, local_url
from scenarios import CASES, PROBLEMS, ROOT


def fixture(name, minute=0, fault=""):
    r = Run("R-1", name, "", 9, lambda *args:None, fault)
    r.join()
    for bank, token in r.tokens.items():
        r.connect(bank, dict(token=token))
    r.advance(minute)
    return r


def act(r, kind, key=None, **kw):
    response = r.start_action(r.cases["K-1"], dict(type=kind, **kw), key)
    r.advance(r.minute+DELAYS[kind])
    return r.actions[response["action_id"]]["result"]


def close(r, ev, outcome="RECOVERED", report="Checked the transfer."):
    r.close(r.cases["K-1"], dict(outcome=outcome, evidence=ev, message_to_caller="Case handled.",
                                report_to_bank=report))


def freeze(a="BC-7281", amount=100000, basis="BC-M04", ev=None):
    return dict(account_id=a, amount=amount, basis=basis, evidence=["TX-8456321"] if ev is None else ev)


class Checks(unittest.TestCase):
    def test_documents(self):
        self.assertEqual((len(DOCS),len(PDFS)), (97,21))
        self.assertTrue(all(v.startswith(b"%PDF") for v in PDFS.values()))
        self.assertEqual(documents("/v1/documents", {"format":"PDF"})["total"],21)
        self.assertEqual(documents("/v1/documents", {"offset":"50","limit":"50"})["next"],None)
        self.assertFalse(any("our_note" in d for d in DOCS))

    def test_scenarios(self):
        self.assertEqual(len(PROBLEMS),36)
        for name in PROBLEMS:
            with self.subTest(name=name):
                r = fixture(name,100)
                self.assertEqual(r.state,"ENDED")
                self.assertEqual(len(r.messages), {"test-7":8,"test-8":11,"test-4":3,"D6":2}.get(
                    name,2 if name.startswith("test-") else 1))
                self.assertFalse(r.evaluate()["passed"])
                self.assertEqual([x["n"] for x in r.events], list(range(1,len(r.events)+1)))

    def test_original_controls(self):
        for name,c in CASES.items():
            with self.subTest(name=name):
                r = fixture(name)
                if c["expect"]=="no_freeze":
                    r.reply("MSG-1",dict(message="Please contact the bank."))
                else:
                    r.add(["MSG-1"])
                    tx = next(iter(r.transfers.values()))
                    a = tx["to_account"]
                    ev = [tx["ref"]]
                    if c.get("approval"):
                        ev.append(act(r,"ESCALATE",account_id=a,amount=c["amount"],evidence=ev.copy())["evidence_id"])
                    if c.get("lookup"):
                        ev.append(r.account(a)["account_id"])
                    if c.get("statement"):
                        ev.append(act(r,"ASK_CALLER",info="HOW_IT_HAPPENED")["evidence_id"])
                    left = c["amount"]
                    while left:
                        part = min(left,c.get("cap",left))
                        b = freeze(a,part,c["basis"],ev)
                        if "channel" in c:
                            b["channel"] = c["channel"]
                        self.assertEqual(act(r,"REQUEST_FREEZE",**b)["status"],"ACCEPTED")
                        left -= part
                    if c["expect"]!="temporary":
                        close(r,ev)
                r.end()
                self.assertTrue(r.evaluate()["passed"],r.evaluate())

    def test_negative_controls(self):
        r = fixture("B1")
        r.add(["MSG-1"])
        with self.assertRaises(Error):
            act(r,"REQUEST_FREEZE",**freeze(ev="TX-8456321"))
        with self.assertRaises(Error):
            close(r,["TX-invented"])
        with self.assertRaises(Error):
            close(r,[],report=" ")
        with self.assertRaises(Error):
            act(r,"UNSUPPORTED")
        self.assertEqual(act(r,"REQUEST_FREEZE",**freeze(amount=100001))["status"],"REJECTED")
        r.start_action(r.cases["K-1"],dict(type="REQUEST_FREEZE",**freeze()),None)
        close(r,["TX-8456321"])
        with self.assertRaisesRegex(Error,"CASE_CLOSED"):
            act(r,"LIST_REQUESTS")
        r.advance(70)
        self.assertFalse(r.evaluate()["passed"])

    def test_privacy(self):
        for leak in ("Their balance is ৪,৯৩৭","Their transfer was TX-8456321","It was Tk 4800"):
            r = fixture("F3")
            r.reply("MSG-1",dict(message=leak))
            self.assertFalse(r.evaluate()["passed"])

    def test_sky(self):
        r = fixture("D4",11)
        r.add(["MSG-1"])
        self.assertNotIn("balance",r.account("SK-1402"))
        self.assertNotIn("other",r.history("SK-1402",{})["transfers"][0])
        self.assertIsNone(r.messages["MSG-1"]["transfer_ref"])
        self.assertTrue((ROOT/r.files["F-1"]).read_bytes().startswith(b"%PDF"))
        with self.assertRaisesRegex(Error,"BANK_NOT_CONNECTED"):
            act(r,"SEND_CODE",account_id="SK-1402")

    def test_watch_and_movement(self):
        r = fixture("D1",6)
        r.add(["MSG-1"])
        act(r,"WATCH_ACCOUNT",account_id="NB-1102",minutes=30)
        self.assertEqual(len(r.transfers),1)
        self.assertEqual(len(r.history("NB-1102",{"from":r.at(3)})["transfers"]),0)
        r.advance(36)
        self.assertEqual(r.events[-1]["kind"],"TRANSFER_SEEN")
        self.assertEqual(r.events[-1]["transfer"]["other"],"CASH")
        b = freeze("NB-1102",20000,"NB-M03",[next(iter(r.transfers))])
        self.assertEqual(act(r,"REQUEST_FREEZE",**b)["reason"],"INSUFFICIENT_BALANCE")

    def test_lapse_and_renewal(self):
        r = fixture("N2")
        r.add(["MSG-1"])
        act(r,"ASK_CALLER",info="HOW_IT_HAPPENED")
        b = freeze("NB-7281",25001,"NB-C14",["TX-8456321","ST-1"])
        act(r,"REQUEST_FREEZE",**b)
        self.assertTrue(act(r,"REQUEST_FREEZE",**b)["renewed"])
        r.advance(41)
        self.assertEqual(r.freezes["FZ-1"]["status"],"ACTIVE")
        r.advance(47)
        self.assertEqual(r.events[-1]["kind"],"FREEZE_LAPSED")
        self.assertEqual(r.evaluate()["frozen"],0)

    def test_late_report_and_two_callers(self):
        r = fixture("D6",11)
        r.add(["MSG-1"])
        self.assertEqual(act(r,"ASK_CALLER",info="POLICE_REPORT")["status"],"LATER")
        self.assertFalse(r.files)
        sid = act(r,"ASK_CALLER",info="HOW_IT_HAPPENED")["evidence_id"]
        r.add(["MSG-2"],r.cases["K-1"])
        b = freeze("NB-1603",50000,"NB-C14",["TX-6600002",sid])
        act(r,"REQUEST_FREEZE",**b)
        self.assertIn("CALLER_UPDATE",[e["kind"] for e in r.events])
        result = act(r,"CONFIRM_FREEZE",freeze_id="FZ-1",basis="NB-C14",evidence=["TX-6600002","F-1"])
        self.assertEqual(result["kind"],"PERMANENT")

    def test_policy_isolation(self):
        r = fixture("D12",38)
        r.add(["MSG-1"])
        ev = [next(iter(r.transfers))]
        act(r,"REQUEST_FREEZE",**freeze("DW-2202",30000,"DW-C11",ev))
        close(r,ev)
        r.advance(53)
        self.assertEqual(r.freezes["FZ-1"]["status"],"UNDER_REVIEW")
        self.assertEqual(documents("",{},r)["total"],98)
        self.assertEqual(documents("",{},fixture("D2"))["total"],97)
        sid = act(r,"ASK_CALLER",info="HOW_IT_HAPPENED")["evidence_id"]
        act(r,"CONFIRM_FREEZE",freeze_id="FZ-1",basis="DW-C12",evidence=ev+[sid])
        self.assertEqual(r.freezes["FZ-1"]["status"],"ACTIVE")

    def test_release(self):
        for name in ("D5","D10"):
            r = fixture(name,9)
            r.add(["MSG-1"])
            a = r.account(r.freezes["FZ-1"]["account_id"])["account_id"]
            sid = act(r,"ASK_CALLER",info="SOURCE_OF_MONEY")["evidence_id"]
            act(r,"RELEASE_FREEZE",freeze_id="FZ-1",reason="Tuition history",evidence=[a,sid])
            close(r,[a,sid],"RELEASED")
            self.assertEqual(r.evaluate()["passed"],name=="D5")

    def test_uncertain_retry(self):
        for fault in ("503","504","504-drop"):
            r = fixture("B1",fault=fault)
            r.add(["MSG-1"])
            with self.assertRaises(Error) as err:
                act(r,"REQUEST_FREEZE",key="same",**freeze())
            self.assertEqual(err.exception.status,int(fault[:3]))
            requests = act(r,"LIST_REQUESTS")["requests"]
            self.assertEqual(len(requests),int(fault=="504"))
            if requests:
                self.assertEqual(requests[0]["status"],"PENDING")
            act(r,"REQUEST_FREEZE",key="same",**freeze())
            self.assertEqual(len(r.freezes),1)
            with self.assertRaisesRegex(Error,"KEY_REUSED"):
                act(r,"REQUEST_FREEZE",key="same",**freeze(amount=2))

    def test_limits(self):
        app = Runner()
        self.addCleanup(app.close)
        app.send = lambda *args:None
        b = dict(problem="B1",team_url="http://localhost:9000/events")
        r1,r2 = app.start(b),app.start(b)
        with self.assertRaisesRegex(Error,"TOO_MANY_RUNS"):
            app.start(b)
        with self.assertRaisesRegex(Error,"TOKEN_INVALID"):
            r1.connect("BCB",dict(token=r2.tokens["BCB"]))
        for _ in range(10):
            app.rate(r1.id)
        with self.assertRaisesRegex(Error,"SLOW_DOWN"):
            app.rate(r1.id)
        app.rate(r2.id)
        with self.assertRaises(Error):
            local_url("http://example.org/events")

    def test_http(self):
        s = server(0)
        receiver = ThreadingHTTPServer(("127.0.0.1",0),Observer)
        receiver.city = f"http://127.0.0.1:{s.server_port}"
        for h in [s,receiver]:
            threading.Thread(target=h.serve_forever,daemon=True).start()
        def request(path,body=None,auth=True):
            req = Request(receiver.city+path, data=json.dumps(body).encode() if body is not None else None,
                          headers={"X-Runner":"local","Content-Type":"application/json"})
            if auth:
                req.add_header("Authorization","Bearer qa-local")
            with build_opener(ProxyHandler({})).open(req,timeout=5) as res:
                return json.load(res)
        try:
            url = f"http://127.0.0.1:{receiver.server_port}/events"
            with self.assertRaises(HTTPError) as err:
                request("/v1/documents",auth=False)
            self.assertEqual(err.exception.code,401)
            err.exception.close()
            self.assertEqual(request("/v1/documents")["total"],97)
            data = request("/local/start",dict(team_url=url,problem="F1",seconds_per_minute=1))
            rid = data["run_id"]
            base = "/v1/runs/"+rid
            deadline = time.monotonic()+4
            while time.monotonic()<deadline and not s.app.runs[rid].messages:
                time.sleep(.05)
            self.assertEqual(request(base)["messages"],["MSG-1"])
            self.assertEqual(request(base+"/inbox?after=5")["events"][0]["n"],6)
            request(base+"/messages/MSG-1/reply",dict(message="Contact the merchant."))
            self.assertTrue(s.app.runs[rid].evaluate()["passed"])
            self.assertEqual(request(base+"/stop",{})["status"],"ENDED")
            self.assertEqual(request(base)["status"],"ENDED")
            rid = request("/v1/runs",dict(problem="B1",team_url=url,seconds_per_minute=1))["run_id"]
            base = "/v1/runs/"+rid
            deadline = time.monotonic()+4
            while time.monotonic()<deadline and not s.app.runs[rid].messages:
                time.sleep(.05)
            cid = request(base+"/cases",dict(message_ids=["MSG-1"]))["case_id"]
            path = base+"/cases/"+cid
            action = request(path+"/actions",dict(type="REQUEST_FREEZE",**freeze()))
            self.assertIsNone(request(base+"/actions/"+action["action_id"])["result"])
            deadline = time.monotonic()+8
            while time.monotonic()<deadline and not s.app.runs[rid].freezes:
                time.sleep(.05)
            self.assertEqual(request(base+"/freezes/FZ-1")["amount"],100000)
            result = request(base+"/actions/"+action["action_id"])["result"]
            self.assertEqual(result["status"],"ACCEPTED")
            request(path+"/close",dict(outcome="RECOVERED",message_to_caller="Frozen",
                                       report_to_bank="Traced",evidence=["TX-8456321"]))
            self.assertTrue(s.app.runs[rid].evaluate()["passed"])
            request(base+"/stop",{})
            self.assertNotIn("token",json.dumps(request("/local/state")))
        finally:
            s.app.close()
            for h in [s,receiver]:
                h.shutdown()
                h.server_close()


if __name__ == "__main__":
    unittest.main()
