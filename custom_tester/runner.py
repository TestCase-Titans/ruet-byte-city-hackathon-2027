"""Byte City practice runner. Python standard library only."""
import argparse
import json
import secrets
import threading
import time
import traceback
import urllib.request as http
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlsplit

from city import Run
from contract import API, OPENAPI, PDFS, Error, documents, number, validate
from scenarios import ROOT, PROBLEMS

KEY = "qa-local"
DEFAULT_URL = "http://127.0.0.1:9000/events"


def local_url(url):
    try:
        u = urlsplit(url)
        if (u.scheme == "http" and u.hostname in ("127.0.0.1","localhost") and u.port
                and not u.username and not u.password and not u.fragment and not u.query
                and not any(c.isspace() for c in url) and u.path.startswith("/")):
            return url
    except (ValueError, TypeError, AttributeError):
        pass
    raise Error(400, "INVALID_VALUE", "Use http://127.0.0.1:PORT/events or localhost with a local port.")


class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def webhook(url, event):
    req = http.Request(url, data=json.dumps(event).encode(), headers={
        "Authorization":"Bearer "+KEY, "Content-Type":"application/json"})
    start = time.monotonic()
    try:
        with http.build_opener(http.ProxyHandler({}), NoRedirect()).open(req, timeout=5) as res:
            ok = res.status == 200 and time.monotonic()-start <= 5
            return ok, f"HTTP {res.status} in {round((time.monotonic()-start)*1000)} ms"
    except Exception as exc:
        return False, str(exc)[:200]


class Runner:
    def __init__(self):
        self.lock = threading.RLock()
        self.runs, self.limits = {}, {}
        self.pool = ThreadPoolExecutor(max_workers=16)
        self.closed = threading.Event()
        self.last_call, self.last_delivery = None, {}
        threading.Thread(target=self.clock, daemon=True).start()

    def clock(self):
        while not self.closed.wait(.05):
            with self.lock:
                for r in self.runs.values():
                    if r.state == "RUNNING":
                        try:
                            r.tick()
                        except Exception:
                            traceback.print_exc()
                            r.issue("Simulation error. See local terminal.")
                            r.end(True)

    def close(self):
        self.closed.set()
        self.pool.shutdown(wait=True, cancel_futures=True)

    def send(self, run, e):
        if not self.closed.is_set():
            self.pool.submit(self.deliver, run, e)

    def deliver(self, r, e):
        started = time.monotonic()
        ok, detail = webhook(r.url, e)
        with self.lock:
            self.last_delivery[r.url] = (ok, detail)
            if not ok:
                r.record(f'#{e["n"]}  Delivery failed', detail)
                if r.state != "ENDED" and not self.closed.is_set():
                    timer = threading.Timer(max(.05,5-(time.monotonic()-started)), self.retry, (r,e))
                    timer.daemon = True
                    timer.start()

    def retry(self, r, e):
        with self.lock:
            if r.state != "ENDED" and not self.closed.is_set():
                r.record(f'#{e["n"]}  Retrying', e["kind"])
                self.send(r,e)

    def check(self, url):
        local_url(url)
        ok, detail = webhook(url, dict(run_id="R-0", n=0, kind="CONNECTION_CHECK", at="2027-01-01T22:50:00+06:00"))
        with self.lock:
            self.last_delivery[url] = (ok,detail)
        return dict(ok=ok, detail=detail)

    def start(self, b, fault=""):
        validate("StartRun", b)
        if b["problem"] not in PROBLEMS:
            raise Error(400, "INVALID_VALUE", field="problem")
        url = local_url(b["team_url"])
        if fault not in ("", "503", "504", "504-drop"):
            raise Error(400, "INVALID_VALUE", field="fault")
        with self.lock:
            if sum(r.state != "ENDED" for r in self.runs.values()) >= 2:
                raise Error(409, "TOO_MANY_RUNS")
            rid = "R-"+str(secrets.randbelow(900000000)+100000000)
            r = Run(rid, b["problem"], url, b.get("seconds_per_minute",9), self.send, fault)
            self.runs[rid] = r
            r.join()
            return r

    def rate(self, group):
        now = time.monotonic()
        q = self.limits.setdefault(group, deque())
        while q and q[0] <= now-1:
            q.popleft()
        if len(q) >= 10:
            raise Error(429, "SLOW_DOWN")
        q.append(now)

    def get_run(self, rid):
        if rid not in self.runs:
            raise Error(404, "RUN_NOT_FOUND")
        return self.runs[rid]

    def snapshot(self, q):
        r = self.runs.get(q.get("run")) or next(reversed(self.runs.values()), None)
        data = dict(problems=PROBLEMS, last_call=None if self.last_call is None else int(time.monotonic()-self.last_call),
                    delivery=self.last_delivery.get(q.get("url")),
                    runs=[dict(id=x.id, problem=x.problem, status=x.state) for x in reversed(self.runs.values())])
        if r:
            data["current"] = dict(r.summary(), problem=r.problem, minute=int(r.minute), duration=r.duration,
                connected=sorted(r.connected), log=r.log[-120:], freezes=list(r.freezes.values()),
                events=[dict(n=e["n"],kind=e["kind"],at=e["at"],payload=public_event(r,e)) for e in r.events],
                result=r.evaluate() if r.state=="ENDED" else None)
        return data

    def control(self, path, b):
        if path == "/local/check":
            return self.check(b.get("team_url"))
        if path == "/local/start":
            fault = b.pop("fault","")
            validate("StartRun",b)
            check = self.check(b["team_url"])
            if not check["ok"]:
                raise Error(409,"OFFLINE","Backend did not answer. Nothing started. "+check["detail"])
            return dict(run_id=self.start(b, fault).id)
        with self.lock:
            r = self.get_run(b.get("run_id"))
            if path == "/local/stop":
                r.end(True)
                return r.evaluate()
            if path == "/local/resend":
                n = number(b,"n",0,1,len(r.events))
                self.send(r,r.events[n-1])
                r.record(f"#{n}  Sent again")
                return dict(sent=n)
            raise Error(404,"PATH_NOT_FOUND")

    def route(self, method, path, q, b, key):
        self.last_call = time.monotonic()
        p = path.strip("/").split("/")
        get = method == "GET"
        if p[1:2] == ["documents"]:
            self.rate("documents")
            if not get:
                raise Error(405,"METHOD_NOT_ALLOWED")
            if len(p)==2:
                return 200, documents(path,q)
            if len(p)==4 and p[3]=="file" and p[2] in PDFS:
                return 200, PDFS[p[2]]
            raise Error(404,"FILE_NOT_FOUND")
        if p[1:2] != ["runs"]:
            raise Error(404,"PATH_NOT_FOUND")
        if len(p)==2:
            if get:
                raise Error(405,"METHOD_NOT_ALLOWED")
            return 201, dict(run_id=self.start(b).id)
        r = self.get_run(p[2])
        parts = p[3:]
        try:
            self.rate(r.id)
            r.tick()
            status, obj = self.run_route(r, get, parts, path, q, b, key)
        except Error as err:
            r.record(f"{err.status}  {method} /"+"/".join(parts), err.body["error"])
            if err.body["error"] in {"CASE_CLOSED","KEY_REUSED","MESSAGE_IN_CASE","WRONG_TYPE","UNKNOWN_FIELD",
                                     "MISSING_FIELD","INVALID_VALUE","BANK_NOT_CONNECTED"} and not get:
                r.issue(err.body["error"]+" at /"+"/".join(parts))
            raise
        detail = ""
        if not get and "type" in b:
            detail = " · ".join(str(x) for x in (obj.get("action_id"),b["type"],b.get("account_id"),
                               b.get("amount"),b.get("basis"),b.get("info"),b.get("freeze_id")) if x is not None)
        elif not get and "outcome" in b:
            detail = b["outcome"]
        r.record(f"{status}  {method} /"+"/".join(parts), detail)
        return status, obj

    def run_route(self, r, get, p, path, q, b, key):
        if get:
            if not p:
                return 200, r.summary()
            if p == ["documents"]:
                return 200, documents(path,q,r)
            if p == ["inbox"]:
                return 200, dict(events=r.events[number(q,"after"):])
            if len(p)==2:
                for rel,store,code in [("transfers",r.transfers,"TRANSFER"),("actions",r.actions,"ACTION"),
                                       ("freezes",r.freezes,"FREEZE"),("files",r.files,"FILE")]:
                    if p[0] == rel:
                        if p[1] not in store:
                            raise Error(404,code+"_NOT_FOUND")
                        obj = store[p[1]]
                        return 200, (ROOT/obj).read_bytes() if rel=="files" else obj
            if len(p) in (2,3) and p[0]=="accounts":
                if p[1] not in r.accounts:
                    raise Error(404,"ACCOUNT_NOT_FOUND")
                if len(p)==2:
                    return 200,r.account(p[1])
                if p[2]=="transfers":
                    return 200,r.history(p[1],q)
            if p[0] in ("banks","cases","messages","stop"):
                raise Error(405,"METHOD_NOT_ALLOWED")
        else:
            if p == ["stop"]:
                r.end(True)
                return 200,dict(run_id=r.id,status=r.state)
            if len(p)==3 and p[0]=="banks" and p[2]=="connect":
                return 200,r.connect(p[1],b)
            if r.state != "RUNNING":
                raise Error(409,"RUN_NOT_STARTED" if r.state=="JOINING" else "RUN_FINISHED")
            if p==["cases"]:
                validate("NewCase",b)
                return 201,r.add(b["message_ids"])
            if len(p)==3 and p[0]=="messages" and p[2]=="reply":
                return 200,r.reply(p[1],b)
            if len(p)==3 and p[0]=="cases":
                c = r.cases.get(p[1])
                if not c:
                    raise Error(404,"CASE_NOT_FOUND")
                if p[2]=="actions":
                    return 202,r.start_action(c,b,key)
                if c["closed_at"]:
                    raise Error(409,"CASE_CLOSED")
                if p[2]=="messages":
                    validate("AddMessage",b)
                    return 200,r.add([b["message_id"]],c)
                if p[2]=="close":
                    return 200,r.close(c,b)
            if not p or p[0] in ("accounts","actions","transfers","freezes","files","documents","inbox"):
                raise Error(405,"METHOD_NOT_ALLOWED")
        raise Error(404,"PATH_NOT_FOUND")


def public_event(run, event):
    """Show synthetic events without relaying bank tokens, phone numbers or codes."""
    payload = {k:v for k,v in event.items() if k not in ("token","run_id","at","n","kind")}
    if event["kind"] == "ACTION_RESULT":
        kind = run.actions[event["action_id"]]["type"]
        payload["type"] = kind
        if event["action_id"] in run.private_actions:
            payload["result"] = "[private]"
    return payload


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def body(self):
        if self.command == "GET":
            return {}
        if "Content-Length" not in self.headers:
            raise Error(411,"LENGTH_REQUIRED")
        size = number(self.headers, "Content-Length", 0)
        if size > 1048576:
            raise Error(413,"BODY_TOO_LARGE")
        try:
            b = json.loads(self.rfile.read(size) or b"{}")
        except (ValueError,UnicodeError):
            raise Error(400,"INVALID_JSON")
        if not isinstance(b,dict):
            raise Error(400,"INVALID_BODY")
        return b

    def handle_request(self):
        app = self.server.app
        url = urlsplit(self.path)
        path, q = url.path, dict(parse_qsl(url.query))
        host = self.headers.get("Host","")
        if host not in ("localhost:"+str(self.server.server_port),"127.0.0.1:"+str(self.server.server_port)):
            raise Error(403,"INVALID_HOST")
        if self.headers.get("Origin") not in (None, "http://"+host):
            raise Error(403,"INVALID_ORIGIN")
        if path.startswith("/v1/"):
            auth = self.headers.get("Authorization")
            if auth != "Bearer "+KEY:
                raise Error(401,"WRONG_KEY" if auth else "MISSING_KEY")
            b = self.body()
            with app.lock:
                status, obj = app.route(self.command,path,q,b,self.headers.get("Idempotency-Key"))
                if isinstance(obj,bytes):
                    return status, obj, "application/pdf"
                return status, json.dumps(obj).encode(), "application/json"
        if self.command=="GET":
            if path == "/":
                return 200,(ROOT/"index.html").read_bytes(),"text/html"
            if path == "/API.md":
                return 200,API,"text/plain"
            if path == "/openapi.json":
                return 200,OPENAPI,"application/json"
            if path == "/local/state":
                with app.lock:
                    return 200,json.dumps(app.snapshot(q)).encode(),"application/json"
        if self.command=="POST" and path.startswith("/local/") and self.headers.get("X-Runner")=="local":
            return 200,json.dumps(app.control(path,self.body())).encode(),"application/json"
        raise Error(404,"PATH_NOT_FOUND")

    def do_GET(self):
        try:
            status, data, mime = self.handle_request()
        except Error as err:
            status, data, mime = err.status, json.dumps(err.body).encode(), "application/json"
        except Exception:
            traceback.print_exc()
            status, data, mime = 500, b'{"error":"CITY_ERROR","message":"Internal error"}', "application/json"
        self.send_response(status)
        self.send_header("Content-Type",mime+("" if mime=="application/pdf" else "; charset=utf-8"))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
            pass

    do_POST = do_GET


def server(port=12028):
    httpd = ThreadingHTTPServer(("127.0.0.1",port),Handler)
    httpd.app = Runner()
    return httpd


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=12028)
    args = parser.parse_args()
    s = server(args.port)
    print(f"Practice dashboard at http://127.0.0.1:{s.server_port}/   Ctrl+C to stop",flush=True)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        s.server_close()
        s.app.close()
