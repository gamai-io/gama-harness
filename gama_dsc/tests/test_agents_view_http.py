"""HTTP contract for /agents/view fields + /stop sid handling used by Agent View."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g


@pytest.fixture
def av_server(monkeypatch):
    monkeypatch.setitem(g.CONFIG, "token", "tok")
    monkeypatch.setattr(g, "agents_status", lambda: {
        "ok": True, "agents": [
            {"sid": "sid-work", "state": "working", "tool": "fs_read", "since": 100, "last_ms": 42, "path": "/tmp/a.txt"},
            {"sid": "sid-block", "state": "blocked", "tool": "shell", "since": 90, "last_ms": 7, "path": ""},
        ], "counts": {"working": 1, "blocked": 1, "idle": 0}})
    monkeypatch.setattr(g, "_sessions_rows", lambda is_loopback=True, token="": [
        {"sid": "sid-work", "name": "Work", "title": "Fix bug", "last": "doing x", "n": 4, "ts": 123, "bench": False},
        {"sid": "sid-block", "name": "Ask", "title": "Approve", "last": "need ok", "n": 2, "ts": 122, "bench": False},
        {"sid": "sid-idle", "name": "", "title": "Old", "last": "done", "n": 1, "ts": 100, "bench": True},
    ])
    monkeypatch.setattr(g, "_running_has", lambda sid: False)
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


def test_agents_view_fields_and_counts(av_server):
    port = av_server
    out = _req(port, "/agents/view?limit=60")
    assert out.get("ok") is True
    agents = out.get("agents") or []
    by = {a["sid"]: a for a in agents}
    w = by["sid-work"]
    assert w["state"] == "working" and w["live"] is True
    assert w["tool"] == "fs_read" and w["last_ms"] == 42 and w["path"] == "/tmp/a.txt"
    assert w["title"] == "Fix bug" and w["name"] == "Work"
    b = by["sid-block"]
    assert b["state"] == "blocked" and b["live"] is True
    # bench idle hidden by default, included with all=1
    assert "sid-idle" not in by
    assert out["counts"] == {"blocked": 1, "working": 1, "idle": 0}
    allout = _req(port, "/agents/view?limit=60&all=1")
    assert "sid-idle" in {a["sid"] for a in allout["agents"]}
    assert _err(port, "/agents/view", token="bad")[0] == 401


def test_stop_endpoint_sid_contract(av_server):
    port = av_server
    r = _req(port, "/stop", "POST", {"sid": "sid-work"})
    assert r.get("ok") is True and r.get("sid") == "sid-work"
    assert r.get("stopped") is False and r.get("running") is False
    assert "No active turn" in r.get("say", "")
    code, er = _err(port, "/stop", "POST", {})
    assert code == 400 and "sid" in er.get("err", "")
    code, er = _err(port, "/stop", "POST", {"sid": "sid-work"}, token="bad")
    assert code == 401
