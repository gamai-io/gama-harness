"""MCP registry add/remove HTTP endpoints (admin gate, confirm, path confinement, manager reload)."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g


@pytest.fixture
def reg_server(tmp_path, monkeypatch):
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


def _req(port, path, body=None, token="tok"):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"X-Token": token}
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data,
                                 headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def _err(port, path, body=None, token="tok"):
    with pytest.raises(urllib.error.HTTPError) as ei:
        _req(port, path, body, token=token)
    return ei.value.code, json.loads(ei.value.read().decode("utf-8"))


def test_mcp_add_remove_http(reg_server, monkeypatch):
    calls = []
    resets = []

    class FakeMgr:
        servers = {}
        tool_map = {}

    def fake_add(args):
        calls.append(("add", dict(args)))
        return {"ok": True, "action": "add", "name": args.get("name")}

    def fake_remove(args):
        calls.append(("remove", dict(args)))
        return {"ok": True, "action": "remove", "name": args.get("name")}

    monkeypatch.setattr(g, "_mcp_add", fake_add)
    monkeypatch.setattr(g, "_mcp_remove", fake_remove)
    monkeypatch.setattr(g, "_mcp_reset", lambda reason="": resets.append(reason))
    monkeypatch.setattr(g, "_nt4_mcp_mgr", lambda wait=6.0: FakeMgr())
    monkeypatch.setattr(g, "_nt4_mcp_apply_disabled", lambda mgr: 0)
    monkeypatch.setattr(g, "_clear_gw_cache", lambda: None)

    # add requires confirm=true
    code, er = _err(reg_server, "/mcp/add", {"name": "srv1", "command": ["python3", "s.py"],
                                              "type": "local"})
    assert code == 400 and "confirm" in er["err"]
    ok = _req(reg_server, "/mcp/add", {"name": "srv1", "command": ["python3", "s.py"],
                                       "type": "local", "confirm": True})
    assert ok["ok"] is True and ok["reloaded"] is True
    assert calls[0][0] == "add" and calls[0][1]["name"] == "srv1" and calls[0][1]["confirm"] is True
    assert resets == ["mcp_registry"]

    code, er = _err(reg_server, "/mcp/remove", {"name": "srv1"})
    assert code == 400 and "confirm" in er["err"]
    rm = _req(reg_server, "/mcp/remove", {"name": "srv1", "confirm": True})
    assert rm["ok"] is True and rm["reloaded"] is True
    assert calls[1] == ("remove", {"name": "srv1"})
    # validation
    code, er = _err(reg_server, "/mcp/add", {"name": "", "confirm": True})
    assert code == 400 and "required" in er["err"]
    code, er = _err(reg_server, "/mcp/add", {"name": "../bad", "confirm": True})
    assert code == 400 and "invalid server name" in er["err"]
    code, er = _err(reg_server, "/mcp/add", {"name": "srv2", "path": "/etc/passwd", "confirm": True})
    assert code == 400 and "path is not allowed" in er["err"]
    code, er = _err(reg_server, "/mcp/remove", {"name": "srv1", "confirm": True}, token="bad")
    assert code == 401
    # allowed /tmp path passes
    okp = _req(reg_server, "/mcp/remove", {"name": "srv1", "path": "/tmp/registry.json", "confirm": True})
    assert okp["ok"] is True
    assert calls[-1][1]["path"] == "/tmp/registry.json"
