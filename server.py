"""HTTP layer. Run: python3 server.py  (PORT env var, default 8000)."""

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from alcovia.service import Service

service = Service()


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.rstrip("/") == "/tools":
            return self._send(200, service.list_tools())
        self._send(404, {"ok": False, "error": {"code": "not_found", "message": "Unknown path."}})

    def do_POST(self):
        path = self.path.rstrip("/")
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        if path == "/reset":
            return self._send(200, service.reset())
        if path.startswith("/tools/"):
            try:
                body = json.loads(raw or b"{}")
            except ValueError:
                return self._send(200, {"ok": False, "error": {
                    "code": "invalid_request", "message": "Body is not valid JSON."}})
            # Tool-level outcomes, refusals included, are 200 with ok:false in the body.
            return self._send(200, service.call(path[len("/tools/"):], body))
        self._send(404, {"ok": False, "error": {"code": "not_found", "message": "Unknown path."}})

    def log_message(self, fmt, *args):
        pass


def main():
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"Alcovia tools listening on http://localhost:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
