"""Loopback traffic drives an instrumented checkout endpoint with repeatable failures."""

import argparse
import http.client
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


BUCKETS = (0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5)
SCENARIOS = ("normal", "incident", "idle")


class Checkout:
    def __init__(self):
        self.lock = threading.Lock()
        self.mode = "normal"
        self.ordinal = 0
        self.counts = {200: 0, 503: 0}
        self.buckets = dict.fromkeys(BUCKETS, 0)
        self.total_seconds = 0.0

    def switch(self, mode):
        if mode not in SCENARIOS:
            raise ValueError("unknown scenario")
        with self.lock:
            if self.mode != mode:
                self.ordinal = 0
                self.mode = mode

    def scenario(self):
        with self.lock:
            return self.mode

    def request(self):
        with self.lock:
            self.ordinal += 1
            failing = self.mode == "incident" and self.ordinal % 10 == 0
        started = time.monotonic()
        time.sleep(0.08 if failing else 0.006)
        elapsed = time.monotonic() - started
        code = 503 if failing else 200
        with self.lock:
            self.counts[code] += 1
            self.total_seconds += elapsed
            for bound in BUCKETS:
                if elapsed <= bound:
                    self.buckets[bound] += 1
        return code

    def metrics(self):
        with self.lock:
            count = sum(self.counts.values())
            rows = [
                "# HELP http_requests_total Completed checkout requests by HTTP status.",
                "# TYPE http_requests_total counter",
                *(f'http_requests_total{{code="{code}"}} {n}' for code, n in self.counts.items()),
                "# HELP http_request_duration_seconds Checkout processing time in seconds.",
                "# TYPE http_request_duration_seconds histogram",
                *(f'http_request_duration_seconds_bucket{{le="{le}"}} {n}'
                  for le, n in self.buckets.items()),
                f'http_request_duration_seconds_bucket{{le="+Inf"}} {count}',
                f"http_request_duration_seconds_count {count}",
                f"http_request_duration_seconds_sum {self.total_seconds}",
                "# HELP checkout_scenario Active traffic generator scenario.",
                "# TYPE checkout_scenario gauge",
                *(f'checkout_scenario{{scenario="{s}"}} {int(self.mode == s)}' for s in SCENARIOS),
            ]
        return "\n".join(rows) + "\n"


class Handler(BaseHTTPRequestHandler):
    def reply(self, body, code=200, mime="application/json"):
        payload = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        app = self.server.app
        if self.path == "/checkout":
            code = app.request()
            self.reply(json.dumps({"ok": code == 200}), code)
        elif self.path == "/metrics":
            self.reply(app.metrics(), mime="text/plain; version=0.0.4; charset=utf-8")
        elif self.path == "/scenario":
            self.reply(json.dumps({"scenario": app.scenario()}))
        elif self.path == "/healthz":
            self.reply('{"ok":true}')
        else:
            self.reply('{"error":"unknown path"}', 404)

    def do_POST(self):
        if self.headers.get("Origin") is not None:
            self.reply('{"error":"use the local CLI"}', 403)
            return
        if self.path not in {f"/scenario/{s}" for s in SCENARIOS}:
            self.reply('{"error":"unknown scenario"}', 404)
            return
        mode = self.path.split("/")[-1]
        self.server.app.switch(mode)
        self.reply(json.dumps({"scenario": mode}))

    def log_request(self, code="-", size="-"):
        if self.command == "POST":
            super().log_request(code, size)


def generate_load(port, app, stop):
    while not stop.is_set():
        started = time.monotonic()
        if app.scenario() != "idle":
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
            try:
                conn.request("GET", "/checkout")
                conn.getresponse().read()
            except (OSError, http.client.HTTPException) as exc:
                print(f"load generator: {exc}", file=sys.stderr)
            finally:
                conn.close()
        stop.wait(max(0, 0.1 - (time.monotonic() - started)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default="127.0.0.1", choices=["127.0.0.1", "0.0.0.0"])
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    with ThreadingHTTPServer((args.bind, args.port), Handler) as server:
        server.app = Checkout()
        stop = threading.Event()
        worker = threading.Thread(target=generate_load, args=(server.server_port, server.app, stop))
        worker.start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
            worker.join()


if __name__ == "__main__":
    main()
