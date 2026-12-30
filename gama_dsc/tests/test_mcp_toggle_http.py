"""MCP per-server toggle HTTP endpoints + disabled state merging."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g


@pytest.fixture
def mcp_server(tmp_path, monkeypatch):
    monkeypatch.setitem(g.CONFIG, "token", "tok")
    monkeypatch.setattr(g, "_external_profile", lambda: False)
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


def _req(port, path, method="GET", body=None, token="tok"):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"X-Token": token}
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data,
                                 headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def _err(port, path, method="GET", body=None, token="tok"):
    with pytest.raises(urllib.error.HTTPError) as ei:
        _req(port, path, method=method, body=body, token=token)
    return ei.value.code, json.loads(ei.value.read().decode("utf-8"))


def test_mcp_servers_includes_disabled_and_flags(mcp_server, monkeypatch):
    class FakeBridge:
        def servers(self):
            return {"ok": True, "backends_total": 2,
                    "stdio": {"servers": {"alpha": {"alive": True, "tools": 3},
                                          "beta": {"alive": False, "tools": 0}},
                              "alive": 1, "count": 2}}
    monkeypatch.setattr(g, "_mcp_bridge", FakeBridge())
    monkeypatch.setattr(g, "_nt4_mcp_disabled", lambda: ["beta"])
    out = _req(mcp_server, "/mcp/servers")
    assert out["ok"] is True and out["disabled"] == ["beta"]
    assert out["stdio"]["servers"]["beta"]["disabled"] is True
    assert out["stdio"]["servers"]["alpha"]["disabled"] is False


def test_mcp_toggle_endpoints(mcp_server, monkeypatch):
    calls = []
    state = {"disabled": []}

    def fake_admin(args):
        calls.append(dict(args))
        srv = args.get("server")
        if args.get("action") == "disable":
            if srv not in state["disabled"]:
                state["disabled"].append(srv)
        elif args.get("action") == "enable":
            state["disabled"] = [x for x in state["disabled"] if x != srv]
        return {"ok": True, "action": args.get("action"), "server": srv,
                "disabled": list(state["disabled"])}

    monkeypatch.setattr(g, "_nt4_mcp_admin", fake_admin)
    monkeypatch.setattr(g, "_nt4_mcp_disabled", lambda: list(state["disabled"]))
    monkeypatch.setattr(g, "_mcp_server_known", lambda n: n == "alpha")
    d = _req(mcp_server, "/mcp/servers/disable", "POST", {"server": "alpha"})
    assert d["ok"] is True and d["action"] == "disable" and d["server"] == "alpha"
    assert d["disabled_now"] == ["alpha"]
    e = _req(mcp_server, "/mcp/servers/enable", "POST", {"name": "alpha"})
    assert e["ok"] is True and e["action"] == "enable"
    assert calls == [{"action": "disable", "server": "alpha"},
                     {"action": "enable", "server": "alpha"}]
    # validation
    code, er = _err(mcp_server, "/mcp/servers/disable", "POST", {"server": "../bad"})
    assert code == 400 and "invalid server name" in er["err"]
    code, er = _err(mcp_server, "/mcp/servers/disable", "POST", {})
    assert code == 400 and "required" in er["err"]
    code, er = _err(mcp_server, "/mcp/servers/disable", "POST", {"server": "unknown-srv"})
    assert code == 400 and "unknown server" in er["err"]
    # enable allows stale names so disabled entries can always be cleared
    monkeypatch.setattr(g, "_mcp_server_known", lambda n: False)
    e2 = _req(mcp_server, "/mcp/servers/enable", "POST", {"server": "stale-srv"})
    assert e2["ok"] is True
    code, er = _err(mcp_server, "/mcp/servers/disable", "POST", {"server": "alpha"}, token="bad")
    assert code == 401
    # failure from admin returns 400 with err
    monkeypatch.setattr(g, "_nt4_mcp_admin", lambda args: {"ok": False, "err": "restart limited"})
    code, er = _err(mcp_server, "/mcp/servers/restart", "POST", {"server": "alpha"})
    assert code == 400 and "restart limited" in er["err"]


def test_mcp_overview_merges_persistent_disabled(mcp_server, monkeypatch):
    import gama_introspect as gi
    monkeypatch.setattr(gi, "_mcp_servers", lambda: {
        "total": 3, "names": ["srvA", "srvB", "srvC"],
        "enabled": ["srvA", "srvB"], "disabled": ["srvC"]})
    monkeypatch.setattr(g, "_nt4_mcp_disabled", lambda: ["srvB"])
    out = _req(mcp_server, "/mcp")
    assert out["ok"] is True
    assert out["disabled"] == ["srvB", "srvC"]
    assert out["enabled"] == ["srvA"]
    assert out["persistent_disabled"] == ["srvB"]


def test_mcp_admin_enable_rebuilds_manager(monkeypatch, tmp_path):
    class FakeMgr:
        servers = {}
        tool_map = {}

        def status(self):
            return {}

    monkeypatch.setattr(g, "_NT4_MCP_DIS", str(tmp_path / "_mcp_disabled.json"))
    monkeypatch.setattr(g, "_nt4_mcp_mgr", lambda wait=6.0: FakeMgr())
    resets = []
    monkeypatch.setattr(g, "_mcp_reset", lambda reason="": resets.append(reason))
    monkeypatch.setattr(g, "_clear_gw_cache", lambda: None)
    monkeypatch.setattr(g, "_nt4_mcp_apply_disabled", lambda mgr: 0)
    r = g._nt4_mcp_admin({"action": "enable", "server": "srvX"})
    assert r["ok"] is True and r["action"] == "enable" and r["reloaded"] is True
    assert resets == ["mcp_enable"]
    assert r["disabled"] == []
