"""Proxy tests. No network and no API key needed: the OpenRouter call is faked."""
import http.client
import io
import json
import os
import sys
import threading
import unittest
from http.server import HTTPServer, ThreadingHTTPServer
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server
from api import chat, images

CHAT_MODEL = "google/gemini-3.8-flash"
MESSAGES = [{"role": "user", "content": "hi"}]
IMAGE_MODEL = "openai/gpt-image-2.6-flare"


class FakeReply(io.BytesIO):
    status = 200


class CleanTest(unittest.TestCase):
    def test_drops_fields_that_bypass_the_model_list(self):
        out = chat.clean({"model": CHAT_MODEL, "messages": MESSAGES, "models": ["other/model"], "tools": [], "plugins": []})
        self.assertEqual(set(out), {"model", "messages", "max_tokens"})

    def test_caps_tokens(self):
        for sent, kept in ((10**9, 8000), (100, 100), (None, 8000), (-1, 8000), ("9", 8000), (True, 8000)):
            self.assertEqual(chat.clean({"model": CHAT_MODEL, "messages": MESSAGES, "max_tokens": sent})["max_tokens"], kept)

    def test_one_image_per_call_at_fixed_quality(self):
        out = images.clean({"model": IMAGE_MODEL, "prompt": "x", "n": 50, "quality": "max"})
        self.assertEqual((out["n"], out["quality"]), (1, "high"))

    def test_rejects_oversized_requests(self):
        image = {"type": "image_url", "image_url": {"url": "data:"}}
        def chat_ok(content, **extra):
            return chat.clean({"model": CHAT_MODEL, "messages": [{"role": "user", "content": content, **extra}]}) is not None
        text = {"type": "text", "text": "x"}
        self.assertTrue(chat_ok([text] + [image] * 4))
        self.assertFalse(chat_ok([text] + [image] * 5))
        self.assertTrue(chat_ok("x" * 50_000))
        self.assertFalse(chat_ok("x" * 50_001))
        self.assertFalse(chat_ok([text, {"type": "file", "file": {}}]))
        self.assertFalse(chat_ok("x", tool_calls=[]))
        def request_ok(*contents):
            messages = [{"role": "user", "content": c} for c in contents]
            return chat.clean({"model": CHAT_MODEL, "messages": messages}) is not None
        self.assertTrue(request_ok("system prompt", [text, image]))
        self.assertFalse(request_ok("x" * 30_000, "x" * 30_000))
        self.assertFalse(request_ok([text] + [image] * 3, [text] + [image] * 3))
        def image_ok(**fields):
            return images.clean({"model": IMAGE_MODEL, "prompt": "x", **fields}) is not None
        self.assertTrue(image_ok(input_references=[image] * 4))
        self.assertFalse(image_ok(input_references=[image] * 5))
        self.assertFalse(image_ok(prompt="x" * 20_001))

    def test_rejects_bad_bodies(self):
        for module in (chat, images):
            for body in (None, [], "x", {}, {"model": "other/model"}, {"model": [CHAT_MODEL]}, {"model": CHAT_MODEL}, {"model": IMAGE_MODEL}):
                self.assertIsNone(module.clean(body))


class HttpTest(unittest.TestCase):
    """Runs the local server and both Vercel handlers over real HTTP."""

    def start(self, handler, cls=HTTPServer):
        srv = cls(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]

    def call(self, port, method, path, body=None, origin=None):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        self.addCleanup(conn.close)
        conn.request(method, path, body, {"Origin": origin} if origin else {})
        res = conn.getresponse()
        return res.status, res.read()

    def check_post(self, port, path, model):
        own, body = f"http://127.0.0.1:{port}", json.dumps({"model": model, "messages": MESSAGES, "prompt": "x", "models": ["other/model"]})
        with mock.patch("urllib.request.urlopen", return_value=FakeReply(b'{"ok":1}')) as upstream:
            self.assertEqual(self.call(port, "POST", path, body)[0], 403)
            self.assertEqual(self.call(port, "POST", path, body, "https://evil.example")[0], 403)
            self.assertEqual(self.call(port, "POST", path, "not json", own)[0], 400)
            self.assertEqual(self.call(port, "POST", path, '{"model":"other/model"}', own)[0], 400)
            upstream.assert_not_called()
            self.assertEqual(self.call(port, "POST", path, body, own), (200, b'{"ok":1}'))
            self.assertNotIn("models", json.loads(upstream.call_args[0][0].data))

    def test_vercel_functions(self):
        with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "test"}):
            self.check_post(self.start(chat.handler), "/api/chat", CHAT_MODEL)
            self.check_post(self.start(images.handler), "/api/images", IMAGE_MODEL)

    def test_local_server(self):
        with mock.patch.object(server.Handler, "log_message"), mock.patch.object(server, "API_KEY", "test"):
            port = self.start(server.Handler, ThreadingHTTPServer)
            with mock.patch.object(server, "ORIGINS", {f"http://127.0.0.1:{port}"}):
                self.check_post(port, "/api/chat", CHAT_MODEL)
                self.check_post(port, "/api/images", IMAGE_MODEL)

    def test_local_server_only_serves_the_page(self):
        with mock.patch.object(server.Handler, "log_message"):
            port = self.start(server.Handler, ThreadingHTTPServer)
            self.assertEqual(self.call(port, "GET", "/")[0], 200)
            for path in ("/.env", "/server.py", "/api/chat.py", "//.env", "/index.html/../.env", "/%2eenv"):
                self.assertEqual(self.call(port, "GET", path)[0], 404, path)


if __name__ == "__main__":
    unittest.main()
