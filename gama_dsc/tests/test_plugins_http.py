"""HTTP contract for POST /plugins (plugin_admin list/reload/enable/disable/info)."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g


@pytest.fixture
def plugins_server(monkeypatch):
    monkeypatch.setitem(g.CONFIG, "token", "tok")
    monkeypatch.setattr(g, "_external_profile", lambda: False)
    import gama_sigil_guard as sigil
    monkeypatch.setattr(sigil, "authorize", lambda *a, **k: {"ok": True})
    calls = []

    def fake_admin(action="list", name=""):
        calls.append((action, name))
        if action == "list":
            return {"ok": True, "action": "list", "count": 1,
                    "plugins": [{"name": "p1", "version": "1.0", "description": "demo",
                                 "enabled": True, "tools": ["p1__hi"], "side_effects": ["read"],
                                 "dir": "/tmp/p1"}],
                    "skipped": [], "tools": ["p1__hi"], "dir": "/tmp/plugins"}
        if action == "info":
            return {"ok": True, "action": "info", "name": name, "enabled": True,
                    "manifest": {"name": name, "version": "1.0"},
                    "tools": {"p1__hi": {"side_effect": "read", "timeout_s": 5,
                                         "command": ["python3", "x.py"], "schema": {}}},
                    "dir": "/tmp/" + name}
        if action in ("enable", "disable"):
            return {"ok": True, "action": action, "name": name,
                    "enabled": action == "enable", "tools": ["p1__hi"], "skipped": 0}
        if action == "reload":
            return {"ok": True, "action": "reload", "count": 1}
        return {"ok": False, "err": "bad action"}

    monkeypatch.setattr(g, "plugin_admin", fake_admin)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), g.HarnessHandler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        yield port, calls
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=3)


def _post(port, path, body, token="tok"):
    data = json.dumps(body).encode("utf-8")
    headers = {"X-Token": token, "Content-Type": "application/json"}
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data,
                                 headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def test_plugins_http_actions(plugins_server):
    port, calls = plugins_server
    lst = _post(port, "/plugins", {"action": "list"})
    assert lst.get("ok") is True and lst.get("count") == 1
    assert lst["plugins"][0]["name"] == "p1"
    assert calls[-1] == ("list", "")
    # default action/list when body dict empty
    d = _post(port, "/plugins", {})
    assert d.get("ok") is True and calls[-1] == ("list", "")
    dis = _post(port, "/plugins", {"action": "disable", "name": "p1"})
    assert dis.get("ok") is True and dis.get("enabled") is False
    assert calls[-1] == ("disable", "p1")
    en = _post(port, "/plugins", {"action": "enable", "name": "p1"})
    assert en.get("ok") is True and en.get("enabled") is True
    assert calls[-1] == ("enable", "p1")
    info = _post(port, "/plugins", {"action": "info", "name": "p1"})
    assert info.get("ok") is True and info["manifest"]["name"] == "p1"
    assert "p1__hi" in info.get("tools", {})
    assert calls[-1] == ("info", "p1")
    rel = _post(port, "/plugins", {"action": "reload"})
    assert rel.get("ok") is True and rel.get("action") == "reload"
    assert calls[-1] == ("reload", "")
    # auth
    with pytest.raises(urllib.error.HTTPError) as ei:
        _post(port, "/plugins", {"action": "list"}, token="bad")
    assert ei.value.code == 401
