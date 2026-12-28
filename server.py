#!/usr/bin/env python3
"""ReadAble server: serves index.html and proxies model calls to OpenRouter.

The API key stays on the server (read from the OPENROUTER_API_KEY env var or the
.env file next to this script) and is never sent to the browser.
Run: python3 server.py   then open http://localhost:8000
"""
import json
import os
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from api import chat, images

ROOT = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("PORT", "8000"))
# Same rules as the Vercel functions: each module holds its endpoint, allowed models and allowed fields.
ROUTES = {"/api/chat": chat, "/api/images": images}
ORIGINS = {f"http://localhost:{PORT}", f"http://127.0.0.1:{PORT}"}
MAX_BODY = 20_000_000  # bytes
PUBLIC_FILES = {"/", "/index.html"}


def load_key():
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    env_path = os.path.join(ROOT, ".env")
    if not key and os.path.exists(env_path):
        with open(env_path) as f:
            for line in f:
                name, _, value = line.strip().partition("=")
                if name.strip() == "OPENROUTER_API_KEY":
                    key = value.strip().strip('"').strip("'")
    return key


API_KEY = load_key()


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def do_GET(self):
        # Only serve the app page — never .env, server.py, or anything else in the folder.
        if self.path.split("?")[0] not in PUBLIC_FILES:
            self.send_error(404)
            return
        super().do_GET()

    do_HEAD = do_GET

    def do_POST(self):
        if self.path not in ROUTES:
            self.send_error(404)
            return
        # Without this, any website open in your browser could spend your credits.
        if self.headers.get("Origin") not in ORIGINS:
            return self.reply(403, {"error": {"message": "Requests must come from the ReadAble page."}})
        route = ROUTES[self.path]
        if not API_KEY:
            return self.reply(500, {"error": {"message": "Server is missing OPENROUTER_API_KEY (.env)."}})
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= MAX_BODY:
                return self.reply(413, {"error": {"message": "Request is empty or too large."}})
            body = json.loads(self.rfile.read(length))
        except (ValueError, TypeError):
            return self.reply(400, {"error": {"message": "Invalid request body."}})
        body = route.clean(body)
        if body is None:
            return self.reply(400, {"error": {"message": "Request not allowed."}})
        req = urllib.request.Request(
            route.UPSTREAM,
            data=json.dumps(body).encode(),
            method="POST",
            headers={
                "Authorization": f"Bearer {API_KEY}",
                "Content-Type": "application/json",
                "HTTP-Referer": f"http://localhost:{PORT}",
                "X-Title": "ReadAble",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=200) as r:
                self.reply(r.status, r.read())
        except urllib.error.HTTPError as e:
            self.reply(e.code, e.read())
        except Exception as e:  # network error, timeout
            self.reply(502, {"error": {"message": f"Could not reach OpenRouter: {e}"}})

    def reply(self, status, payload):
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    print(f"ReadAble running at http://localhost:{PORT}" + ("" if API_KEY else "  (WARNING: no OPENROUTER_API_KEY found)"))
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
