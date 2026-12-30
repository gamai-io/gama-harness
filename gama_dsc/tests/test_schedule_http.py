"""HTTP API for scheduled jobs: GET/POST /schedule (add/list/pause/resume/remove/run_now)."""
import json
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g


@pytest.fixture
def sched_server(tmp_path, monkeypatch):
    monkeypatch.setitem(g.CONFIG, "token", "tok")
    monkeypatch.setattr(g, "_NT3_SCHED", str(tmp_path / "_schedule.json"))
    monkeypatch.setattr(g, "_NT3_SCHED_STARTED", [True])  # do not start loop thread
    monkeypatch.setattr(g, "_nt3_sched_exec_job", lambda job: (True, "ok", 1))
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


def test_schedule_http_crud_flow(sched_server):
    port = sched_server
    lst = _req(port, "/schedule")
    assert lst.get("ok") is True and lst.get("count") == 0 and lst.get("jobs") == []
    assert "running" in lst
    add = _req(port, "/schedule", "POST", {
        "action": "add", "name": "job1", "text": "check status", "every_s": 3600})
    assert add.get("ok") is True and add.get("id") == "job1"
    assert add["job"]["enabled"] is True and add["job"]["every_s"] == 3600
    lst2 = _req(port, "/schedule")
    assert lst2.get("count") == 1
    j = lst2["jobs"][0]
    assert j["name"] == "job1" and j["text"] == "check status" and "in_s" in j
    # HTTP-created jobs get an explicit safe toolset (never full/unrestricted)
    assert isinstance(j.get("tools"), list) and "fs_read" in j["tools"]
    assert "shell" not in j["tools"] and "fs_write" not in j["tools"]
    # pause / resume
    p = _req(port, "/schedule", "POST", {"action": "pause", "name": "job1"})
    assert p.get("ok") is True and p.get("enabled") is False
    assert _req(port, "/schedule")["jobs"][0]["enabled"] is False
    r = _req(port, "/schedule", "POST", {"action": "resume", "name": "job1"})
    assert r.get("ok") is True and r.get("enabled") is True
    # run_now (exec mocked, background thread updates history)
    rn = _req(port, "/schedule", "POST", {"action": "run_now", "name": "job1"})
    assert rn.get("ok") is True and rn.get("started") is True
    # remove
    rm = _req(port, "/schedule", "POST", {"action": "remove", "name": "job1"})
    assert rm.get("ok") is True and rm.get("count") == 0
    assert _req(port, "/schedule")["count"] == 0


def test_schedule_http_validation_and_auth(sched_server):
    port = sched_server
    code, er = _err(port, "/schedule", "POST", {"action": "add", "name": "bad job", "text": "x"})
    assert code == 400
    code, er = _err(port, "/schedule", "POST", {"action": "add", "name": "j", "text": "rm -rf /"})
    assert code == 400 and "ACTION_GATE" in er.get("err", "")
    code, er = _err(port, "/schedule", "POST", {"action": "add", "name": "j", "text": "ok", "cron": "bad cron"})
    assert code == 400
    code, er = _err(port, "/schedule", "POST", {"action": "bogus", "name": "j"})
    assert code == 400
    # duplicate rejected
    ok = _req(port, "/schedule", "POST", {"action": "add", "name": "dup", "text": "ok"})
    assert ok.get("ok") is True
    code, er = _err(port, "/schedule", "POST", {"action": "add", "name": "dup", "text": "ok2"})
    assert code == 400 and "exists" in er.get("err", "")
    # unknown job pause
    code, er = _err(port, "/schedule", "POST", {"action": "pause", "name": "missing"})
    assert code == 400
    # auth
    assert _err(port, "/schedule", token="bad")[0] == 401
    assert _err(port, "/schedule", "POST", {"action": "list"}, token="bad")[0] == 401


def test_schedule_edit_timeout_validation(sched_server):
    port = sched_server
    assert _req(port, "/schedule", "POST", {"action": "add", "name": "e1", "text": "ok"}).get("ok") is True
    code, er = _err(port, "/schedule", "POST", {"action": "edit", "name": "e1", "timeout_s": "abc"})
    assert code == 400 and "timeout_s" in er.get("err", "")
    code, er = _err(port, "/schedule", "POST", {"action": "edit", "name": "e1", "timeout_s": -5})
    assert code == 400
    ok = _req(port, "/schedule", "POST", {"action": "edit", "name": "e1", "timeout_s": 120})
    assert ok.get("ok") is True and ok["job"]["timeout_s"] == 120
