"""GET /session/export?format=html HTTP endpoint (safe standalone HTML)."""
import json
import threading
import urllib.parse
import urllib.request
from collections import deque
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g


@pytest.fixture
def export_server(tmp_path, monkeypatch):
    monkeypatch.setitem(g.CONFIG, "token", "tok")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), g.HarnessHandler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        yield port
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=3)


def _get(port, path):
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path),
                                 headers={"X-Token": "tok"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def test_session_export_html_endpoint(export_server):
    sid = "sid-html-export"
    with g.SESSIONS_LOCK:
        g.SESSIONS[sid] = deque([
            {"role": "user", "content": "Hello <script>alert(1)</script> token sk-1234567890abcdef"},
            {"role": "assistant", "content": "**bold** & <b>raw</b>\nline2"},
        ], maxlen=g.HIST_MAX)
        g.SESS_META[sid] = {"ts": 1, "n": 2, "title": "T <i>x</i>"}
    try:
        out = _get(export_server, "/session/export?sid=" + urllib.parse.quote(sid) + "&format=html")
        assert out.get("ok") is True, out
        assert out.get("format") == "html"
        doc = out.get("html") or ""
        assert doc.startswith("<!DOCTYPE html>")
        assert "Content-Security-Policy" in doc
        assert "<script" not in doc.lower()
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in doc
        assert "<b>raw</b>" not in doc and "&lt;b&gt;raw&lt;/b&gt;" in doc
        assert "sk-1234567890abcdef" not in doc
        assert "<title>" in doc and "&lt;script&gt;" in doc  # title escaped, never raw
        assert "line2" in doc
        # markdown path untouched
        md = _get(export_server, "/session/export?sid=" + urllib.parse.quote(sid) + "&format=md")
        assert md.get("ok") is True and md.get("format") == "markdown"
        assert "markdown" in md
    finally:
        with g.SESSIONS_LOCK:
            g.SESSIONS.pop(sid, None)
            g.SESS_META.pop(sid, None)


def test_html_export_scrubs_nested_and_configured_secret(export_server, monkeypatch):
    import gama_redact as gr
    sid = "sid-html-nested"
    monkeypatch.setenv("GAMA_TEST_TOKEN", "opaqueconfigured123")
    monkeypatch.setattr(gr, "_SECRET_VALUES", [])
    monkeypatch.setattr(gr, "_SECRET_CACHE_TS", 0.0)
    with g.SESSIONS_LOCK:
        g.SESSIONS[sid] = deque([
            {"role": "user", "content": [{"type": "text", "text": "nested sk-1234567890abcdef"}]},
            {"role": "assistant", "content": "opaque secret: opaqueconfigured123 end"},
        ], maxlen=g.HIST_MAX)
        g.SESS_META[sid] = {"ts": 1, "n": 2}
    try:
        out = _get(export_server, "/session/export?sid=" + urllib.parse.quote(sid) + "&format=html")
        assert out.get("ok") is True, out
        doc = out.get("html") or ""
        assert "sk-1234567890abcdef" not in doc
        assert "opaqueconfigured123" not in doc
        assert "opaque secret:" in doc
        md = _get(export_server, "/session/export?sid=" + urllib.parse.quote(sid) + "&format=md")
        assert "opaqueconfigured123" not in (md.get("markdown") or "")
        assert "sk-1234567890abcdef" not in (md.get("markdown") or "")
    finally:
        monkeypatch.setattr(gr, "_SECRET_VALUES", [])
        monkeypatch.setattr(gr, "_SECRET_CACHE_TS", 0.0)
        with g.SESSIONS_LOCK:
            g.SESSIONS.pop(sid, None)
            g.SESS_META.pop(sid, None)
