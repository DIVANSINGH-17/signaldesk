"""Run with python3 app.py, optionally passing --port."""
import argparse
import json
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from usage import Snapshot

ROOT = Path(__file__).resolve().parent
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css"), "/mark.svg": ("mark.svg", "image/svg+xml")}


class Handler(BaseHTTPRequestHandler):
    def __init__(self, *args, snapshot, **kwargs):
        self.snapshot = snapshot
        super().__init__(*args, **kwargs)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/api/usage":
            try:
                params = parse_qs(url.query, keep_blank_values=True)
                if params.keys() - {"from", "to", "service", "q"} or any(len(v) != 1 for v in params.values()):
                    raise ValueError("Use from, to, service and q at most once each.")
                payload = self.snapshot.query({k: v[0] for k, v in params.items()})
            except ValueError as exc:
                self.send_json(400, {"error": str(exc)})
                return
            self.send_json(200, payload)
        elif url.path in ASSETS:
            name, mime = ASSETS[url.path]
            self.respond(200, mime, (ROOT / "static" / name).read_bytes())
        else:
            self.send_error(404)

    def send_json(self, status, payload):
        self.respond(status, "application/json", json.dumps(payload, allow_nan=False).encode())

    def respond(self, status, mime, body):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)


def make_server(port):
    snapshot = Snapshot.load(ROOT / "service-usage.json")
    return ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, snapshot=snapshot))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Local service usage dashboard")
    parser.add_argument("--port", type=int, default=8000)
    with make_server(parser.parse_args().port) as server:
        print(f"Dashboard available at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
