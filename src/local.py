"""Rehearse the whole station on a laptop.

    python src/local.py            # broadcast once, then serve the desk
    python src/local.py --once     # just make one episode and exit
    python src/local.py --serve    # serve whatever is already in out/

DynamoDB is swapped for an in-memory dict and S3 for the out/ folder, so this
needs no AWS resources — though it does still call Amazon Polly for the voice,
which is the one part of the station that cannot be faked convincingly.
"""

from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

OUT = ROOT.parent / "out"
os.environ.setdefault("CITY_NAME", "Karachi")
os.environ.setdefault("CITY_LAT", "24.8607")
os.environ.setdefault("CITY_LON", "67.0011")
os.environ.setdefault("TABLE_NAME", "")
os.environ.setdefault("AUDIO_BUCKET", "")
os.environ.setdefault("LOCAL_OUT", str(OUT))
os.environ.setdefault("SKIP_COMPREHEND", "1")
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")

from broadcast import broadcast  # noqa: E402
from station import handler  # noqa: E402


class Desk(BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self._send(204, b"", "text/plain")

    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith("/episodes/"):
            f = OUT / Path(path).name
            if f.exists():
                self._send(200, f.read_bytes(), "audio/wav")
                return
            self._send(404, b"no such episode", "text/plain")
            return
        self._dispatch("GET")

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode("utf-8") if length else "{}"
        self._dispatch("POST", body)

    def _dispatch(self, method: str, body: str = ""):
        path = urlparse(self.path).path
        result = handler(
            {"rawPath": path, "requestContext": {"http": {"method": method, "path": path}}, "body": body},
            None,
        )
        ctype = (result.get("headers") or {}).get("Content-Type", "text/plain")
        self._send(result.get("statusCode", 200), (result.get("body") or "").encode("utf-8"), ctype)

    def _send(self, status: int, body: bytes, content_type: str):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def log_message(self, fmt, *args):
        sys.stderr.write("  %s\n" % (fmt % args))


def make_one():
    OUT.mkdir(exist_ok=True)
    ep = broadcast(trigger="local")
    print(json.dumps({k: ep[k] for k in ("number", "title", "form", "duration", "words", "writer")}, indent=2))
    print("score:   ", json.dumps(ep["score"]))
    print("audio:   ", OUT / Path(ep["audio_url"]).name)
    print("note:    ", ep["producer_note"])
    return ep


def main():
    args = set(sys.argv[1:])
    if "--serve" not in args:
        make_one()
    if "--once" in args:
        return
    host, port = "127.0.0.1", int(os.environ.get("PORT", "8080"))
    print(f"\nNocturne FM desk: http://{host}:{port}", flush=True)
    ThreadingHTTPServer((host, port), Desk).serve_forever()


if __name__ == "__main__":
    main()
