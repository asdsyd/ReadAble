"""Vercel serverless function: POST /api/chat -> OpenRouter chat completions (vision, Opus art director/reviewer, Google image fallback).
The OpenRouter key comes from the OPENROUTER_API_KEY environment variable and never reaches the browser."""
import json
import os
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlsplit

UPSTREAM = "https://openrouter.ai/api/v1/chat/completions"
ALLOWED = {"google/gemini-3.8-flash", "google/gemini-3.1-flash-image", "anthropic/claude-opus-5.5"}
FIELDS = {"model", "messages", "max_tokens", "temperature", "reasoning", "modalities"}
MAX_TOKENS = 8000
MAX_TEXT = 50_000  # characters in one request
MAX_IMAGES = 4     # the original plus up to 3 logos


def same_origin(headers):
    """True when the call comes from this app's own page. Stops other websites from spending
    your credits through a visitor's browser. It does not stop scripts, which can fake headers."""
    host = headers.get("X-Forwarded-Host") or headers.get("Host") or ""
    return bool(host) and urlsplit(headers.get("Origin") or "").netloc == host


def small_enough(messages):
    """True for plain text and image messages within the size the app needs. Input tokens cost money too."""
    if not isinstance(messages, list):
        return False
    text = images = 0
    for m in messages:
        if not isinstance(m, dict) or set(m) != {"role", "content"}:
            return False
        content = m["content"]
        for part in content if isinstance(content, list) else [{"type": "text", "text": content}]:
            kind = part.get("type") if isinstance(part, dict) else None
            if kind == "text" and isinstance(part.get("text"), str):
                text += len(part["text"])
            elif kind == "image_url":
                images += 1
            else:
                return False
    return 0 < text <= MAX_TEXT and images <= MAX_IMAGES


def clean(body):
    """Keep only the fields the app uses, or return None if the request is not allowed.
    Without this, OpenRouter's "models", "tools" or "plugins" fields would get past ALLOWED."""
    if not isinstance(body, dict) or not isinstance(body.get("model"), str) or body["model"] not in ALLOWED:
        return None
    if not small_enough(body.get("messages")):
        return None
    out = {k: v for k, v in body.items() if k in FIELDS}
    n = out.get("max_tokens")
    out["max_tokens"] = min(n, MAX_TOKENS) if type(n) is int and n > 0 else MAX_TOKENS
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
