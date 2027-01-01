"""Batch mode for the original editable scenarios, using the new runner."""
import argparse
import json
import threading
import time
from runner import DEFAULT_URL, local_url, server
from scenarios import CASES, ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--wait", action="store_true")
    parser.add_argument("--port", type=int, default=12028)
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--timeout", type=float, default=45)
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("Timeout must be positive.")
    chosen = {k:v for k,v in CASES.items() if not args.ids or v["id"] in args.ids}
    if set(args.ids)-{v["id"] for v in chosen.values()}:
        parser.error("Unknown local case. Use --list.")
    if args.list:
        for c in chosen.values():
            print(c["id"], c["test"], "->", c["expect"])
        return 0
    local_url(args.url)
    s = server(args.port)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    results = []
    path = ROOT/f"results-{time.time_ns()}.json"
    print(f"Batch runner at http://127.0.0.1:{s.server_port} · CITY_KEY=qa-local")
    try:
        if args.wait:
            input("Start the isolated local backend, then press Enter. ")
        for name, c in chosen.items():
            finished = False
            r = s.app.start(dict(problem=name, team_url=args.url, seconds_per_minute=1))
            deadline = time.monotonic()+args.timeout
            while time.monotonic() < deadline:
                with s.app.lock:
                    finished = bool(r.replies or r.closures or
                                    (c["expect"]=="temporary" and r.freezes))
                    if finished or r.state=="ENDED":
                        break
                time.sleep(.05)
            time.sleep(.65)
            with s.app.lock:
                if not finished:
                    r.issue("Timed out" if r.connected else "No bank callbacks")
                r.end()
                result = r.evaluate()
                result["id"] = c["id"]
                results.append(result)
                print(c["id"], "PASS" if result["passed"] else "CHECK", result["issues"], flush=True)
                path.write_text(json.dumps(results,indent=2),encoding="utf8")
                if not r.connected:
                    break
    finally:
        s.shutdown()
        s.server_close()
        s.app.close()
    print(sum(x["passed"] for x in results),"passed of",len(chosen),"selected.",path.name)
    return int(len(results)!=len(chosen) or any(not r["passed"] for r in results))


if __name__ == "__main__":
    raise SystemExit(main())
