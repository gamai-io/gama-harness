"""Tests for MCP Streamable HTTP remote client (gama_mcp_remote.MCPHttp)."""
import contextlib
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

import gama_mcp_oauth
import gama_ssrf
from gama_mcp_remote import MAX_BODY_BYTES, MCPHttp
from gama_mcp_stdio import MCPStdio, MCPRemoteError


@pytest.fixture(autouse=True)
def _public_dns(monkeypatch):
    # Default: do not do real DNS; tests opt into loopback or override resolve.
    monkeypatch.setattr(gama_ssrf, "_ssrf_resolve", lambda host, port=None: ["93.184.216.34"])
    monkeypatch.delenv("GAMA_MCP_REMOTE", raising=False)
    monkeypatch.delenv("GAMA_PROFILE", raising=False)
    monkeypatch.delenv("GAMA_ALLOW_OPERATOR", raising=False)
    monkeypatch.delenv("GAMA_MCP_ALLOW_LOOPBACK", raising=False)
    monkeypatch.delenv("GAMA_SSRF_ALLOW_HOSTS", raising=False)
    monkeypatch.delenv("GAMA_SSRF_ALLOW_LOCAL", raising=False)
    monkeypatch.delenv("GAMA_MCP_SERVERS_PATH", raising=False)
    monkeypatch.delenv("GAMA_MCP_OAUTH_STORE", raising=False)
    monkeypatch.delenv("GAMA_MCP_SECRETS_DIR", raising=False)


@pytest.fixture
def remote_env(monkeypatch):
    monkeypatch.setenv("GAMA_MCP_REMOTE", "1")
    monkeypatch.setenv("GAMA_PROFILE", "code")
    monkeypatch.setenv("GAMA_MCP_ALLOW_LOOPBACK", "1")


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # noqa: A003
        pass

    def _handle(self, method):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        rec = {
            "method": method,
            "path": self.path,
            "headers": {str(k).lower(): str(v) for k, v in self.headers.items()},
            "body": body,
        }
        self.server.app.records.append(rec)
        try:
            self.server.app.handler(self.server.app, self, method, rec, body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_POST(self):  # noqa: N802
        self._handle("POST")

    def do_DELETE(self):  # noqa: N802
        self._handle("DELETE")


@contextlib.contextmanager
def _http_server(handler_fn):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    srv.daemon_threads = True
    srv.app = SimpleNamespace(records=[], handler=handler_fn)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        port = srv.server_address[1]
        yield "http://127.0.0.1:%d/mcp" % port, srv.app
    finally:
        srv.shutdown()
        srv.server_close()


def _send(h, status, body=b"", content_type="application/json", headers=None):
    h.send_response(status)
    if content_type:
        h.send_header("Content-Type", content_type)
    h.send_header("Content-Length", str(len(body)))
    for k, v in (headers or {}).items():
        h.send_header(k, v)
    h.end_headers()
    if body:
        h.wfile.write(body)


def _json(h, obj, status=200, headers=None):
    _send(h, status, json.dumps(obj).encode("utf-8"), "application/json", headers)


def _sse(h, events, headers=None):
    chunks = []
    for ev in events:
        chunks.append("event: message\ndata: %s\n\n" % json.dumps(ev))
    _send(h, 200, "".join(chunks).encode("utf-8"), "text/event-stream", headers)


def _empty(h, status=204):
    _send(h, status, b"", content_type=None)


def _mcp_json_handler(state):
    """Minimal JSON MCP server; state lets tests tweak tools/call behavior."""

    def handle(app, h, method, rec, body):
        if method == "DELETE":
            state.setdefault("deletes", []).append(rec)
            _empty(h, 204)
            return
        msg = json.loads(body.decode("utf-8"))
        rpc = msg.get("method")
        rid = msg.get("id")
        if rpc == "initialize":
            state["init"] = state.get("init", 0) + 1
            _json(h, {
                "jsonrpc": "2.0", "id": rid,
                "result": {
                    "protocolVersion": msg.get("params", {}).get("protocolVersion"),
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "fake", "version": "1"},
                    "instructions": "fake instructions",
                },
            }, headers={"Mcp-Session-Id": state.get("session", "sess-1")})
        elif rpc == "notifications/initialized":
            _empty(h, 202)
        elif rpc == "tools/list":
            _json(h, {"jsonrpc": "2.0", "id": rid, "result": {"tools": [
                {"name": "echo", "description": "e", "inputSchema": {"type": "object"}}]}})
        elif rpc == "tools/call":
            state["calls"] = state.get("calls", 0) + 1
            hook = state.get("call_hook")
            if hook and hook(app, h, rec, msg):
                return
            args = msg.get("params", {}).get("arguments") or {}
            res = {"ok": True, "echo": args.get("x")}
            _json(h, {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": json.dumps(res)}]}})
        elif rpc == "ping":
            _json(h, {"jsonrpc": "2.0", "id": rid, "result": {}})
        else:
            _json(h, {"jsonrpc": "2.0", "id": rid,
                      "error": {"code": -32601, "message": "method not found"}})

    return handle


def test_gate_profile_transport_url_header_validation(monkeypatch):
    # gate off
    monkeypatch.setenv("GAMA_PROFILE", "code")
    with pytest.raises(MCPRemoteError, match="GAMA_MCP_REMOTE"):
        MCPHttp("srv", "https://mcp.example.com/mcp")
    monkeypatch.setenv("GAMA_MCP_REMOTE", "1")
    # external / empty profile refused
    monkeypatch.delenv("GAMA_PROFILE", raising=False)
    with pytest.raises(MCPRemoteError, match="external"):
        MCPHttp("srv", "https://mcp.example.com/mcp")
    monkeypatch.setenv("GAMA_PROFILE", "external")
    with pytest.raises(MCPRemoteError, match="external"):
        MCPHttp("srv", "https://mcp.example.com/mcp")
    # operator override allows external
    monkeypatch.setenv("GAMA_ALLOW_OPERATOR", "1")
    m = MCPHttp("srv", "https://mcp.example.com/mcp")
    assert m.proc is None and m.tools == [] and m.by_name == {}
    assert m.cached_tools is False and m.offline is False and m._killed is False
    assert isinstance(m, MCPStdio)
    # unsupported transport
    with pytest.raises(MCPRemoteError, match="sse"):
        MCPHttp("srv", "https://mcp.example.com/mcp", transport="sse")
    monkeypatch.delenv("GAMA_ALLOW_OPERATOR")
    monkeypatch.setenv("GAMA_PROFILE", "code")
    # url / header validation
    with pytest.raises(MCPRemoteError, match="https"):
        MCPHttp("srv", "http://example.com/mcp")
    with pytest.raises(MCPRemoteError, match="loopback"):
        MCPHttp("srv", "http://127.0.0.1:9000/mcp")
    with pytest.raises(MCPRemoteError, match="userinfo"):
        MCPHttp("srv", "https://user:pw@mcp.example.com/mcp")
    with pytest.raises(MCPRemoteError, match="fragment"):
        MCPHttp("srv", "https://mcp.example.com/mcp#frag")
    with pytest.raises(MCPRemoteError, match="env:"):
        MCPHttp("srv", "https://mcp.example.com/mcp",
                headers={"Authorization": "Bearer literal"})
    with pytest.raises(MCPRemoteError, match="header name"):
        MCPHttp("srv", "https://mcp.example.com/mcp",
                headers={"Bad Header": "env:MCP_TOKEN"})
    with pytest.raises(MCPRemoteError, match="not allowed"):
        MCPHttp("srv", "https://mcp.example.com/mcp",
                headers={"Host": "env:MCP_TOKEN"})
    # loopback http requires explicit flag
    monkeypatch.setenv("GAMA_MCP_ALLOW_LOOPBACK", "1")
    ok = MCPHttp("srv", "http://127.0.0.1:9000/mcp")
    assert ok.transport == "streamable-http"


def test_json_sse_session_notifications_teardown_and_lazy_reconnect(remote_env):
    state = {"session": "sess-123"}

    def handler(app, h, method, rec, body):
        if method == "DELETE":
            state["deletes"] = state.get("deletes", 0) + 1
            state["delete_sid"] = rec["headers"].get("mcp-session-id")
            _empty(h, 204)
            return
        msg = json.loads(body.decode("utf-8"))
        rpc = msg.get("method")
        rid = msg.get("id")
        if rpc == "initialize":
            state["init"] = state.get("init", 0) + 1
            _json(h, {"jsonrpc": "2.0", "id": rid, "result": {
                "protocolVersion": msg["params"]["protocolVersion"],
                "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
                "serverInfo": {"name": "fake", "version": "1"},
                "instructions": "hello",
            }}, headers={"Mcp-Session-Id": "sess-123"})
        elif rpc == "notifications/initialized":
            _empty(h, 202)
        elif rpc == "tools/list":
            _json(h, {"jsonrpc": "2.0", "id": rid, "result": {"tools": [
                {"name": "echo", "description": "e", "inputSchema": {"type": "object"}}]}})
        elif rpc == "resources/list":
            _json(h, {"jsonrpc": "2.0", "id": rid,
                      "result": {"resources": [{"uri": "file:///a", "name": "a"}]}})
        elif rpc == "prompts/list":
            _json(h, {"jsonrpc": "2.0", "id": rid,
                      "result": {"prompts": [{"name": "p", "description": "d"}]}})
        elif rpc == "tools/call":
            state["calls"] = state.get("calls", 0) + 1
            notif = {"jsonrpc": "2.0", "method": "notifications/tools/list_changed",
                     "params": {"k": 1}}
            resp = {"jsonrpc": "2.0", "id": rid, "result": {"content": [
                {"type": "text", "text": json.dumps(
                    {"ok": True, "echo": msg["params"]["arguments"].get("x")})}]}}
            _sse(h, [notif, resp])
        elif rpc == "ping":
            _json(h, {"jsonrpc": "2.0", "id": rid, "result": {}})
        else:
            _json(h, {"jsonrpc": "2.0", "id": rid,
                      "error": {"code": -32601, "message": "nope"}})

    with _http_server(handler) as (url, app):
        m = MCPHttp("srv", url, timeout=5)
        try:
            with m.lock:
                m._spawn()
            assert m.protocol_version == "2025-11-25"
            assert m.server_info.get("name") == "fake"
            assert m.instructions == "hello"
            assert [t["name"] for t in m.tools] == ["echo"]
            assert "echo" in m.by_name
            assert m.resources_cache and m.resources_cache[0]["uri"] == "file:///a"
            assert m.prompts_cache and m.prompts_cache[0]["name"] == "p"
            assert m.session_id == "sess-123"
            assert m.alive(deep=False) is True

            posts = [r for r in app.records if r["method"] == "POST"]
            init_rec = [r for r in posts if json.loads(r["body"]).get("method") == "initialize"][0]
            assert "application/json" in init_rec["headers"]["accept"]
            assert "text/event-stream" in init_rec["headers"]["accept"]
            assert init_rec["headers"]["content-type"].startswith("application/json")
            for r in posts:
                rpc = json.loads(r["body"]).get("method")
                if rpc != "initialize":
                    assert r["headers"].get("mcp-session-id") == "sess-123", rpc

            out = m.call("echo", {"x": "a"}, timeout=5)
            assert out.get("ok") is True and out.get("echo") == "a"
            out2 = m.call("echo", {"x": "b"}, timeout=5)
            assert out2.get("echo") == "b"
            notes = m.drain_notifications()
            assert len(notes) == 2
            assert any(n["method"] == "notifications/tools/list_changed"
                       and n["params"] == {"k": 1} and n["server"] == "srv"
                       and "ts" in n for n in notes)
            assert m.drain_notifications() == []

            # teardown sends best-effort DELETE with session id
            with m.lock:
                m._teardown_locked()
            assert state.get("deletes") == 1
            assert state.get("delete_sid") == "sess-123"
            assert m.session_id == ""
            assert m.alive(deep=False) is False

            # lazy reconnect on next call
            out3 = m.call("echo", {"x": "c"}, timeout=5)
            assert out3.get("echo") == "c"
            assert state.get("init") == 2
        finally:
            with m.lock:
                m._killed = True
                m._teardown_locked()


def test_ssrf_check_every_request_and_block(remote_env, monkeypatch):
    state = {}
    with _http_server(_mcp_json_handler(state)) as (url, app):
        calls = {"n": 0}
        orig = gama_ssrf._ssrf_check

        def spy(u):
            calls["n"] += 1
            return orig(u)

        monkeypatch.setattr(gama_ssrf, "_ssrf_check", spy)
        monkeypatch.setattr(gama_ssrf, "_ssrf_resolve",
                            lambda host, port=None: ["127.0.0.1"])
        m = MCPHttp("srv", url, timeout=5)
        try:
            m._spawn()
            assert m.call("echo", {"x": "1"}, timeout=5).get("ok") is True
            # initialize, initialized, tools/list, tools/call -> 4 SSRF checks
            assert calls["n"] == 4
            with m.lock:
                m._killed = True
                m._teardown_locked()
            # teardown DELETE is also SSRF-checked
            assert calls["n"] == 5
        finally:
            with m.lock:
                m._killed = True
                m._teardown_locked()

    # private IP is refused before any connection
    monkeypatch.setattr(gama_ssrf, "_ssrf_resolve", lambda host, port=None: ["10.0.0.5"])
    m2 = MCPHttp("srv2", "https://mcp.example.com/mcp", timeout=2)
    with pytest.raises(MCPRemoteError, match="ssrf blocked"):
        m2._spawn()
    r = m2.call("echo", {})
    assert r.get("ok") is False and "ssrf blocked" in r.get("err", "")

    # public resolution returns IPs for pinning
    monkeypatch.setattr(gama_ssrf, "_ssrf_resolve", lambda host, port=None: ["93.184.216.34"])
    m3 = MCPHttp("srv3", "https://mcp.example.com/mcp", timeout=2)
    assert m3._ssrf_guard() == ("mcp.example.com", ["93.184.216.34"])


def test_redirect_blocked(remote_env):
    def handler(app, h, method, rec, body):
        _send(h, 302, b"", content_type=None,
              headers={"Location": "http://127.0.0.1:1/elsewhere"})

    with _http_server(handler) as (url, app):
        m = MCPHttp("srv", url, timeout=3)
        try:
            with pytest.raises(MCPRemoteError, match="redirect blocked"):
                with m.lock:
                    m._spawn()
            assert len(app.records) == 1
            assert all(r["path"] == "/mcp" for r in app.records)
        finally:
            with m.lock:
                m._killed = True
                m._teardown_locked()


def test_header_refs_resolved_per_call_and_never_stored(remote_env, monkeypatch, tmp_path):
    monkeypatch.setenv("MCP_TEST_TOKEN", "secret-one")
    monkeypatch.setenv("GAMA_MCP_SECRETS_DIR", str(tmp_path))
    (tmp_path / "tok.txt").write_text("vault-one\n", encoding="utf-8")
    state = {}
    with _http_server(_mcp_json_handler(state)) as (url, app):
        m = MCPHttp("srv", url, timeout=5,
                    headers={"X-Auth": "env:MCP_TEST_TOKEN", "X-Vault": "vault:tok.txt"})
        try:
            m._spawn()
            posts = [r for r in app.records if r["method"] == "POST"]
            assert posts and all(r["headers"].get("x-auth") == "secret-one" for r in posts)
            assert all(r["headers"].get("x-vault") == "vault-one" for r in posts)

            monkeypatch.setenv("MCP_TEST_TOKEN", "secret-two")
            assert m.call("echo", {"x": "a"}, timeout=5).get("ok") is True
            call_rec = [r for r in app.records
                        if r["method"] == "POST"
                        and json.loads(r["body"]).get("method") == "tools/call"][-1]
            assert call_rec["headers"]["x-auth"] == "secret-two"
            assert call_rec["headers"]["x-vault"] == "vault-one"

            # refs stored, secret values never stored or exposed
            assert m.headers == {"X-Auth": "env:MCP_TEST_TOKEN", "X-Vault": "vault:tok.txt"}
            blob = repr(m) + repr(m.__dict__) + json.dumps(m.info())
            assert "secret-one" not in blob and "secret-two" not in blob
            assert "vault-one" not in blob
        finally:
            with m.lock:
                m._killed = True
                m._teardown_locked()


def test_oauth_per_call_401_retry_once_and_500_no_retry(remote_env, monkeypatch):
    tokens = {"cur": "tok-old"}
    access_calls = []
    invalidations = []

    def fake_access_token(server, path=None, store=None):
        access_calls.append((server, tokens["cur"]))
        return tokens["cur"]

    def fake_invalidate(server, path=None, store=None):
        invalidations.append(server)
        tokens["cur"] = "tok-new"
        return {"ok": True, "server": server, "invalidated": True}

    monkeypatch.setattr(gama_mcp_oauth, "access_token", fake_access_token)
    monkeypatch.setattr(gama_mcp_oauth, "invalidate", fake_invalidate)

    state = {}

    def handler(app, h, method, rec, body):
        if method == "DELETE":
            _empty(h, 204)
            return
        msg = json.loads(body.decode("utf-8"))
        rpc = msg.get("method")
        rid = msg.get("id")
        if rpc == "initialize":
            _json(h, {"jsonrpc": "2.0", "id": rid, "result": {
                "protocolVersion": msg["params"]["protocolVersion"],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "oauth", "version": "1"},
            }}, headers={"Mcp-Session-Id": "s-oauth"})
        elif rpc == "notifications/initialized":
            _empty(h, 202)
        elif rpc == "tools/list":
            _json(h, {"jsonrpc": "2.0", "id": rid, "result": {"tools": [
                {"name": "echo", "inputSchema": {"type": "object"}},
                {"name": "boom", "inputSchema": {"type": "object"}}]}})
        elif rpc == "tools/call":
            tool = msg["params"]["name"]
            auth = rec["headers"].get("authorization")
            if tool == "boom":
                _send(h, 500, b'{"error":"server"}', "application/json")
                return
            if auth == "Bearer tok-old":
                _send(h, 401, b'{"error":"expired"}', "application/json")
                return
            _json(h, {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": json.dumps({"ok": True, "auth": auth})}]}})
        else:
            _json(h, {"jsonrpc": "2.0", "id": rid, "result": {}})

    with _http_server(handler) as (url, app):
        m = MCPHttp("oauthsrv", url, oauth={"enabled": True}, timeout=5)
        try:
            m._spawn()
            # every request fetched token per call
            assert len(access_calls) >= 3
            out = m.call("echo", {}, timeout=5)
            assert out.get("ok") is True and out.get("auth") == "Bearer tok-new"
            assert invalidations == ["oauthsrv"]
            call_recs = [r for r in app.records
                         if r["method"] == "POST"
                         and json.loads(r["body"]).get("method") == "tools/call"]
            assert [r["headers"].get("authorization") for r in call_recs] == [
                "Bearer tok-old", "Bearer tok-new"]
            # next call fetches token again for that call
            n_before = len(access_calls)
            out2 = m.call("echo", {}, timeout=5)
            assert out2.get("auth") == "Bearer tok-new"
            assert len(access_calls) > n_before
            # 500 on tools/call: no retry
            recs_before = len(app.records)
            bad = m.call("boom", {}, timeout=5)
            assert bad.get("ok") is False and "500" in bad.get("err", "")
            boom_recs = [r for r in app.records[recs_before:]
                         if r["method"] == "POST"
                         and json.loads(r["body"]).get("method") == "tools/call"]
            assert len(boom_recs) == 1
            assert len(invalidations) == 1
        finally:
            with m.lock:
                m._killed = True
                m._teardown_locked()


def test_timeout_no_retry_and_body_size_cap(remote_env):
    state = {}

    def handler(app, h, method, rec, body):
        if method == "DELETE":
            _empty(h, 204)
            return
        msg = json.loads(body.decode("utf-8"))
        rpc = msg.get("method")
        rid = msg.get("id")
        if rpc == "initialize":
            _json(h, {"jsonrpc": "2.0", "id": rid, "result": {
                "protocolVersion": msg["params"]["protocolVersion"],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "slow", "version": "1"},
            }}, headers={"Mcp-Session-Id": "s-slow"})
        elif rpc == "notifications/initialized":
            _empty(h, 202)
        elif rpc == "tools/list":
            _json(h, {"jsonrpc": "2.0", "id": rid, "result": {"tools": [
                {"name": "slow", "inputSchema": {"type": "object"}},
                {"name": "big", "inputSchema": {"type": "object"}}]}})
        elif rpc == "tools/call":
            tool = msg["params"]["name"]
            if tool == "slow":
                time.sleep(1.2)
                _json(h, {"jsonrpc": "2.0", "id": rid, "result": {"content": []}})
            else:
                # advertise a body larger than the cap (no need to actually send it)
                h.send_response(200)
                h.send_header("Content-Type", "application/json")
                h.send_header("Content-Length", str(MAX_BODY_BYTES + 16))
                h.end_headers()
        else:
            _json(h, {"jsonrpc": "2.0", "id": rid, "result": {}})

    with _http_server(handler) as (url, app):
        m = MCPHttp("srv", url, timeout=5)
        try:
            m._spawn()
            t0 = time.time()
            r = m.call("slow", {}, timeout=0.35)
            elapsed = time.time() - t0
            assert r.get("ok") is False and r.get("timeout") is True
            assert elapsed < 0.9
            slow_recs = [x for x in app.records
                         if x["method"] == "POST"
                         and json.loads(x["body"]).get("method") == "tools/call"]
            assert len(slow_recs) == 1

            big = m.call("big", {}, timeout=3)
            assert big.get("ok") is False and "too large" in big.get("err", "")
            all_calls = [x for x in app.records
                         if x["method"] == "POST"
                         and json.loads(x["body"]).get("method") == "tools/call"]
            assert len(all_calls) == 2
        finally:
            with m.lock:
                m._killed = True
                m._teardown_locked()


def test_404_reinit_only_for_non_mutating(remote_env):
    state = {"mode": "ok"}

    def handler(app, h, method, rec, body):
        if method == "DELETE":
            _empty(h, 204)
            return
        msg = json.loads(body.decode("utf-8"))
        rpc = msg.get("method")
        rid = msg.get("id")
        if rpc == "initialize":
            state["init"] = state.get("init", 0) + 1
            _json(h, {"jsonrpc": "2.0", "id": rid, "result": {
                "protocolVersion": msg["params"]["protocolVersion"],
                "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": {"name": "reinit", "version": "1"},
            }}, headers={"Mcp-Session-Id": "s-%d" % state["init"]})
        elif rpc == "notifications/initialized":
            _empty(h, 202)
        elif rpc == "tools/list":
            _json(h, {"jsonrpc": "2.0", "id": rid, "result": {"tools": [
                {"name": "echo", "inputSchema": {"type": "object"}}]}})
        elif rpc == "resources/list":
            state["res"] = state.get("res", 0) + 1
            if state["mode"] == "404-res" and not state.get("did404"):
                state["did404"] = True
                _send(h, 404, b"", content_type=None)
                return
            _json(h, {"jsonrpc": "2.0", "id": rid, "result": {"resources": []}})
        elif rpc == "tools/call":
            state["calls"] = state.get("calls", 0) + 1
            if state["mode"] == "404-call":
                _send(h, 404, b"", content_type=None)
                return
            _json(h, {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": json.dumps({"ok": True})}]}})
        else:
            _json(h, {"jsonrpc": "2.0", "id": rid, "result": {}})

    with _http_server(handler) as (url, app):
        m = MCPHttp("srv", url, timeout=5)
        try:
            m._spawn()
            assert state.get("init") == 1
            # non-mutating method 404 -> re-init + retry once
            state["mode"] = "404-res"
            state["res"] = 0
            out = m.resources_list(timeout=5)
            assert out.get("ok") is True
            assert state.get("init") == 2
            assert state.get("res") == 3  # 404, spawn discovery, retried call
            # mutating tools/call 404 -> no retry (and no re-init inside the call)
            state["mode"] = "404-call"
            before = state.get("calls", 0)
            bad = m.call("echo", {}, timeout=5)
            assert bad.get("ok") is False and "404" in bad.get("err", "")
            assert state.get("calls", 0) - before == 1
            assert state.get("init") == 2
        finally:
            with m.lock:
                m._killed = True
                m._teardown_locked()
