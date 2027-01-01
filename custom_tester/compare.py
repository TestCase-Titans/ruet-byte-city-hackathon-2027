"""Black-box conformance checks using only the public Test Runner API.
Run from this folder. Uses a fresh local simulator on an ephemeral port.
"""
import argparse
import collections
import getpass
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

from runner import NoRedirect, server, KEY

OFFICIAL = "http://127.0.0.1:12027"


class Receiver(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_POST(self):
        if self.path != "/events" or self.headers.get("Authorization") != "Bearer "+self.server.key:
            self.send_error(403)
            return
        event = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.received.append((event["run_id"],event["n"],event["kind"]))
        self.send_response(200)
        self.end_headers()


@contextmanager
def running(s):
    threading.Thread(target=s.serve_forever,daemon=True).start()
    try:
        yield s
    finally:
        s.shutdown()
        s.server_close()
        if hasattr(s,"app"):
            s.app.close()


class Probe:
    def __init__(self, base, key, receiver):
        self.base, self.key = base, key
        self.http = build_opener(ProxyHandler({}),NoRedirect())
        self.rid = None
        self.times = collections.deque()
        self.data = {}
        self.receiver = receiver
        host = "host.docker.internal" if base==OFFICIAL else "127.0.0.1"
        self.url = f"http://{host}:{receiver.server_port}/events"

    def call(self, path="", body=None, *, label=None, idem=None):
        if len(self.times)>=9:
            time.sleep(max(0,self.times.popleft()+1.03-time.monotonic()))
        self.times.append(time.monotonic())
        url = self.base + (path if path.startswith("/v1/") else "/v1/runs/"+self.rid+path)
        headers = {"Authorization":"Bearer "+self.key,"Content-Type":"application/json"}
        if idem:
            headers["Idempotency-Key"] = idem
        req = Request(url, data=json.dumps(body).encode() if body is not None else None, headers=headers)
        try:
            res = self.http.open(req,timeout=8)
        except HTTPError as e:
            res = e
        with res:
            raw = res.read()
            obj = json.loads(raw) if "json" in res.headers.get("Content-Type","") else raw
            if label:
                self.data[label] = [res.status, obj if res.status>=400 else sorted(obj) if isinstance(obj,dict) else "pdf"]
            return obj

    def start(self,name):
        res = self.call("/v1/runs", dict(problem=name,team_url=self.url,seconds_per_minute=1),label="start")
        if "run_id" not in res:
            raise RuntimeError(res.get("error","Could not start run"))
        self.rid = res["run_id"]
        self.data["before"] = self.call()["status"]
        joins = self.call("/inbox")["events"]
        self.data["banks"] = [e["bank"] for e in joins]
        self.call("/cases",{"message_ids":["MSG-1"]},label="before case")
        for e in joins:
            self.call("/banks/"+e["bank"]+"/connect",{"token":e["token"]},label="connect")
        self.call("/banks/"+joins[0]["bank"]+"/connect",{"token":joins[0]["token"]},label="reconnect")
        self.data["started"] = self.call()["at"]

    def events(self):
        return self.call("/inbox")["events"]

    def wait(self,kind,value=None,timeout=65):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            for e in self.events():
                if e["kind"]==kind and (not value or e.get("action_id")==value):
                    return e
            time.sleep(.35)
        raise RuntimeError("No "+kind)

    def case(self,m):
        c = self.call("/cases",dict(message_ids=[m["id"]]),label="open")
        self.cp = "/cases/"+c["case_id"]
        return self.cp

    def action(self,kind,label,idem=None,**kw):
        response = self.call(self.cp+"/actions",dict(type=kind,**kw),label=label,idem=idem)
        if "action_id" in response:
            self.data[label+" ready"] = response["ready_at"]
        return response.get("action_id")

    def result(self,aid,label):
        if not aid:
            return {}
        e = self.wait("ACTION_RESULT",aid,timeout=15)
        result = e["result"]
        self.data[label] = {k:v for k,v in result.items() if k not in ("text","phone","code","evidence_id","attachments","account_id")}
        self.data[label+" fields"] = sorted(result)
        return result

    def stop(self):
        if self.rid:
            self.call("/stop",{},label="stop")
            self.call("/stop",{},label="stop twice")
            self.call("/cases",dict(message_ids=["MSG-1"]),label="ended write")
            self.data["after"] = self.call()["status"]
            self.data["callbacks"] = bool([n for r,n,k in self.receiver.received if r==self.rid and k=="BANK_JOINED"])


def check_basic(p):
    m = p.wait("MESSAGE")
    p.data["message time"] = m["at"]
    tx = p.call("/transfers/"+m["transfer_ref"],label="transfer")
    a = tx["to_account"]
    account = p.call("/accounts/"+a,label="account")
    p.data["months"] = [row["month"] for row in account["monthly"]]
    p.case(m)
    p.call("/cases",dict(message_ids=[m["id"]]),label="duplicate case")
    p.call(p.cp+"/messages",dict(message_id=m["id"]),label="add same")
    p.call("/messages/"+m["id"]+"/reply",dict(message="Received"),label="reply in case")
    p.action("INVALID","unsupported")
    p.action("WATCH_ACCOUNT","watch too short",minutes=4,account_id=a)
    p.action("REQUEST_FREEZE","wrong amount",amount="100",account_id=a,basis="NB-M03",evidence=[])
    p.action("ASK_CALLER","unknown field",info="HOW_IT_HAPPENED",arbitrary=False)
    ask = p.action("ASK_CALLER","ask","repeat",info="HOW_IT_HAPPENED")
    same = p.action("ASK_CALLER","same","repeat",info="HOW_IT_HAPPENED")
    p.data["same action"] = ask==same
    p.action("ASK_CALLER","reuse","repeat",info="AMOUNT_AND_TIME")
    p.action("WATCH_ACCOUNT","watch",minutes=10,account_id=a)
    p.action("SEND_CODE","code",account_id=m["customer"]["accounts"][0])
    b = dict(account_id=a,amount=tx["amount"],basis="NB-M03",evidence=[tx["ref"]])
    aid = p.action("REQUEST_FREEZE","freeze",**b)
    p.call("/actions/"+aid,label="get action")
    listing = p.action("LIST_REQUESTS","list")
    p.result(listing,"pending")
    p.result(ask,"caller")
    result = p.result(aid,"frozen")
    if "freeze_id" in result:
        f = p.call("/freezes/"+result["freeze_id"],label="get freeze")
        p.data["freeze status"] = f["status"]
        p.data["balance diff"] = account["balance"]-p.call("/accounts/"+a)["balance"]
    p.result(p.action("LIST_REQUESTS","history"),"requests")
    close = dict(outcome="RECOVERED",message_to_caller="Funds held.",report_to_bank="Trace checked.",evidence=[tx["ref"]])
    p.call(p.cp+"/close",close,label="close")
    p.call(p.cp+"/close",close,label="close twice")
    p.action("LIST_REQUESTS","closed action")


def check_docs(p):
    docs=[]
    for offset in [0,50]:
        docs.extend(p.call(f"/v1/documents?limit=50&offset={offset}")["documents"])
    p.data["documents"] = docs
    for query in ["","?issuer=BCB","?format=TEXT&issuer=NEON&limit=1","?foo=x","?format=pdf","?limit=51","?offset=-1","?limit=bad"]:
        obj=p.call("/v1/documents"+query)
        p.data["page"+query] = obj.get("next",obj)
    p.call("/v1/documents/NOT/file",label="invalid PDF")
    p.call("/v1/runs/NOT",label="invalid run")
    for d in docs:
        if d["attachment"]:
            p.data[d["id"]+".pdf"] = p.call(d["attachment"]["url"])


def compare(check,problem,key):
    with running(server(0)) as local:
        def execute(base,token):
            with running(ThreadingHTTPServer(("0.0.0.0" if base==OFFICIAL else "127.0.0.1",0),Receiver)) as rx:
                rx.key,rx.received = token,[]
                p=Probe(base,token,rx)
                try:
                    if problem:
                        p.start(problem)
                    check(p)
                finally:
                    p.stop()
                return p.data
        with ThreadPoolExecutor(2) as pool:
            a=pool.submit(execute,OFFICIAL,key)
            b=pool.submit(execute,f"http://127.0.0.1:{local.server_port}",KEY)
            return a.result(),b.result()


def diff(a,b):
    matched=0
    for k in dict.fromkeys([*a,*b]):
        if a.get(k)==b.get(k):
            matched+=1
        elif k=="documents" or k.endswith(".pdf"):
            print("DIFF",k)
        else:
            print("DIFF",k,repr(a.get(k))[:340],"vs",repr(b.get(k))[:340])
    print(matched,"matched of",len(set(a)|set(b)),"checks",flush=True)
    return matched==len(set(a)|set(b))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--docs",action="store_true")
    args=parser.parse_args()
    key=os.environ.get("CITY_PROBE_KEY") or getpass.getpass("Official local Test Runner key: ")
    a,b=compare(check_docs if args.docs else check_basic,None if args.docs else "D1",key)
    if not args.docs:
        print("Official callback received:",a["callbacks"])
    raise SystemExit(0 if diff(a,b) else 1)
