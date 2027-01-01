"""Optional webhook observer for practicing the dashboard without a backend."""
import argparse
import json
import urllib.request as http
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from runner import KEY


class Observer(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_POST(self):
        if self.path != "/events" or self.headers.get("Authorization") != "Bearer "+KEY:
            self.send_error(403)
            return
        e = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(200)
        self.end_headers()
        self.wfile.flush()
        print(e["run_id"], e["n"], e["kind"], flush=True)
        if e["kind"]=="BANK_JOINED":
            path = f'/v1/runs/{e["run_id"]}/banks/{e["bank"]}/connect'
            req = http.Request(self.server.city+path, data=json.dumps(dict(token=e["token"])).encode(),
                               headers={"Authorization":"Bearer "+KEY, "Content-Type":"application/json"})
            with http.build_opener(http.ProxyHandler({})).open(req,timeout=4):
                pass


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=9001)
    parser.add_argument("--city-port",type=int,default=12028)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1",args.port),Observer) as receiver:
        receiver.city = f"http://127.0.0.1:{args.city_port}"
        print(f"Observer at http://127.0.0.1:{args.port}/events · No decisions or case handling")
        try:
            receiver.serve_forever()
        except KeyboardInterrupt:
            pass
