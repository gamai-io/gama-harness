"""MCPManager remote server lifecycle wiring (start/call/restart/status/stop)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import gama_mcp_stdio as ms


class _H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def _reply(self, code, obj=None, headers=None):
        b = json.dumps(obj).encode() if obj is not None else b""
        self.send_response(code)
        if obj is not None:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if b:
            self.wfile.write(b)

    def do_DELETE(self):
        self.server.app["deletes"] += 1
        self._reply(204)

    def do_POST(self):
        raw = self._body()
        msg = json.loads(raw.decode("utf-8"))
        m = msg.get("method")
        rid = msg.get("id")
        app = self.server.app
        if m == "initialize":
            app["inits"] += 1
            self._reply(200, {"jsonrpc": "2.0", "id": rid, "result": {
                "protocolVersion": msg["params"].get("protocolVersion"),
                "capabilities": {"tools": {}}, "serverInfo": {"name": "fake", "version": "1"}}},
                headers={"Mcp-Session-Id": "sid-test"})
        elif m == "notifications/initialized":
            self._reply(202)
        elif m == "tools/list":
            self._reply(200, {"jsonrpc": "2.0", "id": rid, "result": {"tools": [
                {"name": "echo", "description": "e", "inputSchema": {"type": "object"}}]}})
        elif m == "tools/call":
            args = msg.get("params", {}).get("arguments") or {}
            self._reply(200, {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": json.dumps({"echo": args.get("x")})}]}})
        elif m == "ping":
            self._reply(200, {"jsonrpc": "2.0", "id": rid, "result": {}})
        else:
            self._reply(200, {"jsonrpc": "2.0", "id": rid,
                              "error": {"code": -32601, "message": "no"}})


def test_manager_starts_calls_restarts_status_and_stops_remote(tmp_path, monkeypatch):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _H)
    srv.app = {"inits": 0, "deletes": 0}
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        url = "http://127.0.0.1:%d/mcp" % srv.server_address[1]
        reg = tmp_path / "mcp_servers.json"
        reg.write_text(json.dumps({"servers": {"remtest": {
            "type": "remote", "url": url, "transport": "streamable-http", "enabled": True}}}), encoding="utf-8")
        monkeypatch.setenv("GAMA_MCP_SERVERS_PATH", str(reg))
        monkeypatch.setenv("GAMA_MCP_TOOL_CACHE", str(tmp_path / "cache.json"))
        monkeypatch.setenv("GAMA_MCP_REMOTE", "1")
        monkeypatch.setenv("GAMA_PROFILE", "code")
        monkeypatch.setenv("GAMA_MCP_ALLOW_LOOPBACK", "1")
        monkeypatch.delenv("GAMA_EXTRA_MCP", raising=False)

        mgr = ms.MCPManager()
        mgr.start(blocking=True)
        try:
            assert "remtest" in mgr.servers
            assert "echo" in mgr.tool_map
            assert srv.app["inits"] >= 1
            r = mgr.call("echo", {"x": 7}, timeout=10)
            assert r.get("ok") is True, r
            st = mgr.status(deep=False)
            assert st["remtest"]["alive"] is True
            assert st["remtest"].get("transport") == "streamable-http"
            before = srv.app["inits"]
            assert mgr.restart("remtest") is True
            assert srv.app["inits"] > before
            assert "echo" in mgr.tool_map
        finally:
            mgr.stop()
        assert srv.app["deletes"] >= 1
        assert mgr.servers == {}
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=3)
