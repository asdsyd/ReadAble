"""Vercel serverless function: POST /api/images -> OpenRouter Images API (GPT Image 2.6).
The OpenRouter key comes from the OPENROUTER_API_KEY environment variable and never reaches the browser."""
import json
import os
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlsplit

UPSTREAM = "https://openrouter.ai/api/v1/images"
ALLOWED = {"openai/gpt-image-2.6-sunburst", "openai/gpt-image-2.6-flare"}
FIELDS = {"model", "prompt", "n", "aspect_ratio", "quality", "output_format", "output_compression", "input_references"}
MAX_PROMPT = 20_000  # characters
MAX_IMAGES = 4       # the original plus up to 3 logos


def same_origin(headers):
    """True when the call comes from this app's own page. Stops other websites from spending
    your credits through a visitor's browser. It does not stop scripts, which can fake headers."""
    host = headers.get("X-Forwarded-Host") or headers.get("Host") or ""
    return bool(host) and urlsplit(headers.get("Origin") or "").netloc == host


def clean(body):
    """Keep only the fields the app uses, or return None if the request is not allowed."""
    if not isinstance(body, dict) or not isinstance(body.get("model"), str) or body["model"] not in ALLOWED:
        return None
    prompt, refs = body.get("prompt"), body.get("input_references", [])
    if not isinstance(prompt, str) or not 0 < len(prompt) <= MAX_PROMPT:
        return None
    if not isinstance(refs, list) or len(refs) > MAX_IMAGES:
        return None
    out = {k: v for k, v in body.items() if k in FIELDS}
    out["n"], out["quality"] = 1, "high"  # OpenRouter also takes "xhigh" and "max", which cost more
    return out


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if not same_origin(self.headers):
            return self.reply(403, {"error": {"message": "Requests must come from the ReadAble page."}})
        key = os.environ.get("OPENROUTER_API_KEY", "").strip()
        if not key:
            return self.reply(500, {"error": {"message": "Server is missing OPENROUTER_API_KEY."}})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        except (ValueError, TypeError):
            return self.reply(400, {"error": {"message": "Invalid request body."}})
        body = clean(body)
        if body is None:
            return self.reply(400, {"error": {"message": "Request not allowed."}})
        site = os.environ.get("VERCEL_PROJECT_PRODUCTION_URL", "localhost")
        req = urllib.request.Request(UPSTREAM, data=json.dumps(body).encode(), method="POST", headers={
            "Authorization": f"Bearer {key}", "Content-Type": "application/json",
            "HTTP-Referer": f"https://{site}", "X-Title": "ReadAble"})
        try:
            with urllib.request.urlopen(req, timeout=170) as r:
                self.reply(r.status, r.read())
        except urllib.error.HTTPError as e:
            self.reply(e.code, e.read())
        except Exception as e:
            self.reply(502, {"error": {"message": f"Could not reach OpenRouter: {e}"}})

    def do_GET(self):
        self.reply(405, {"error": {"message": "Use POST."}})

    def reply(self, status, payload):
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
