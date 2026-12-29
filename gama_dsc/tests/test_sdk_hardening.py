"""SDK hardening: TLS verify, same-origin redirects, SSE streaming, errors."""
import json
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import gama_harness_sdk as sdk


class _Server:
    def __init__(self, handler_cls):
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def url(self, path=""):
        return "http://127.0.0.1:%d%s" % (self.port, path)

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.thread.join(timeout=3)


def test_tls_context_verify_modes():
    cl = sdk.GamaClient("https://example.test", token="t", verify_tls=True)
    h = [x for x in cl._opener.handlers if type(x).__name__ == "HTTPSHandler"]
    assert h and h[0]._context.verify_mode == ssl.CERT_REQUIRED
    assert h[0]._context.check_hostname is True

    cl2 = sdk.GamaClient("https://example.test", token="t", verify_tls=False)
    h2 = [x for x in cl2._opener.handlers if type(x).__name__ == "HTTPSHandler"]
    assert h2 and h2[0]._context.verify_mode == ssl.CERT_NONE
    assert h2[0]._context.check_hostname is False


def test_same_origin_redirect_followed_and_307_keeps_post_body():
    seen = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path == "/start":
                self.send_response(302)
                self.send_header("Location", "/final")
                self.end_headers()
                return
            if self.path == "/final":
                body = json.dumps({"ok": True, "path": "/final", "token": self.headers.get("X-Token")}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n) if n else b""
            seen.append((self.path, raw.decode(), self.headers.get("X-Token")))
            if self.path == "/post":
                self.send_response(307)
                self.send_header("Location", "/post-final")
                self.end_headers()
                return
            if self.path == "/post-final":
                body = json.dumps({"ok": True, "got": json.loads(raw.decode())}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(404)
            self.end_headers()

    s = _Server(H)
    try:
        cl = sdk.GamaClient(s.url(), token="tok")
        r = cl.request("GET", "/start")
        assert r["ok"] is True and r["path"] == "/final" and r["token"] == "tok"
        r2 = cl.request("POST", "/post", body={"hello": "world"})
        assert r2["ok"] is True and r2["got"] == {"hello": "world"}
        assert any(p == "/post-final" and tok == "tok" and "world" in raw for p, raw, tok in seen)
    finally:
        s.close()


def test_cross_origin_redirect_blocked_before_second_host():
    hits = {"other": 0}

    class Other(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            hits["other"] += 1
            if self.headers.get("X-Token"):
                hits["token"] = self.headers.get("X-Token")
            self.send_response(200)
            self.end_headers()

    other = _Server(Other)

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", other.url("/steal"))
            self.end_headers()

    s = _Server(H)
    try:
        cl = sdk.GamaClient(s.url(), token="secret-token")
        r = cl.request("GET", "/start")
        assert r.get("ok") is False and r.get("status") == 302
        assert "redirect blocked" in str(r.get("err") or "")
        assert hits["other"] == 0
        assert "token" not in hits

        with pytest.raises(sdk.GamaError) as ei:
            list(cl.iter_sse("/start"))
        assert "302" in str(ei.value)
        assert hits["other"] == 0
        assert "token" not in hits

        cl_nf = sdk.GamaClient(s.url(), token="secret-token", follow_redirects=False)
        r2 = cl_nf.request("GET", "/start")
        assert r2.get("status") == 302 and "redirect blocked" in str(r2.get("err") or "")
    finally:
        s.close()
        other.close()


def _sse_handler(first_sent_evt=None, finished_evt=None):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n:
                self.rfile.read(n)
            if self.path == "/error401":
                b = b'{"err":"bad token"}'
                self.send_response(401)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
                return
            if self.path == "/notsse":
                b = b'{"ok":true}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
                return
            if self.path == "/slow":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.end_headers()
                self.wfile.write(b": comment\r\nevent: delta\r\ndata: {\"text\":\"first\"}\r\n\r\n")
                self.wfile.flush()
                if first_sent_evt is not None:
                    first_sent_evt.set()
                time.sleep(0.5)
                self.wfile.write(b"event: done\ndata: {\"say\":\"first final\"}\n\n")
                self.wfile.flush()
                if finished_evt is not None:
                    finished_evt.set()
                return
            if self.path == "/chat_stream":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self.wfile.write(b'event: delta\ndata: {"text": "Hel"}\n\n')
                self.wfile.write(b'event: delta\ndata: {"text": "lo"}\n\n')
                self.wfile.write(b'event: multi\ndata: {"a":\n')
                self.wfile.write(b'data: 1}\n\n')
                self.wfile.write(b'event: badjson\ndata: {not json\n\n')
                self.wfile.write(b'event: done\ndata: {"say": "Hello", "ok": true}\n\n')
                self.wfile.flush()
                return
            if self.path == "/doneonly":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self.wfile.write(b"data: [DONE]\n\n")
                self.wfile.flush()
                return
            self.send_response(404)
            self.end_headers()

    return H


def test_sse_streams_incrementally_and_parses_events():
    first = threading.Event()
    finished = threading.Event()
    s = _Server(_sse_handler(first, finished))
    try:
        cl = sdk.GamaClient(s.url(), token="tok", stream_timeout=5)
        got = []
        for ev, payload in cl.iter_sse("/slow", body={"text": "hi"}):
            got.append((ev, payload))
            if ev == "delta":
                assert first.wait(1)
                assert not finished.is_set()  # first delta received before server finished
        assert got[0] == ("delta", {"text": "first"})
        assert got[1] == ("done", {"say": "first final"})
        assert finished.wait(1)

        events = list(cl.iter_sse("/chat_stream", body={"text": "hi"}))
        assert events[0] == ("delta", {"text": "Hel"})
        assert events[1] == ("delta", {"text": "lo"})
        assert events[2] == ("multi", {"a": 1})
        assert events[3] == ("badjson", "{not json")
        assert events[4] == ("done", {"say": "Hello", "ok": True})

        assert list(cl.iter_sse("/doneonly", body={"text": "hi"})) == [("message", "[DONE]")]
    finally:
        s.close()


def test_chat_stream_helpers_and_errors():
    s = _Server(_sse_handler())
    try:
        cl = sdk.GamaClient(s.url(), token="tok")
        seen = []
        txt = cl.chat_stream_text("hi", sid="sid-1", on_event=lambda ev, pl: seen.append((ev, pl)))
        assert txt == "Hello"
        assert any(ev == "delta" for ev, _ in seen)

        with pytest.raises(sdk.GamaError) as e1:
            list(cl.iter_sse("/error401", body={"text": "hi"}))
        assert "401" in str(e1.value)
        with pytest.raises(sdk.GamaError) as e2:
            list(cl.iter_sse("/notsse", body={"text": "hi"}))
        assert "text/event-stream" in str(e2.value)
    finally:
        s.close()


def test_request_compatibility_http_error_dict():
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            b = b'{"err":"nope"}'
            self.send_response(400)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

    s = _Server(H)
    try:
        cl = sdk.GamaClient(s.url(), token="tok")
        r = cl.health()
        assert isinstance(r, dict) and r.get("ok") is False and r.get("status") == 400 and r.get("err") == "nope"
    finally:
        s.close()


def test_chat_stream_text_rejects_truncated_stream():
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n:
                self.rfile.read(n)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(b'event: delta\ndata: {"text": "partial"}\n\n')
            self.wfile.flush()

    s = _Server(H)
    try:
        cl = sdk.GamaClient(s.url(), token="tok")
        with pytest.raises(sdk.GamaError) as ei:
            cl.chat_stream_text("hi", sid="s")
        assert "before done" in str(ei.value)
    finally:
        s.close()
