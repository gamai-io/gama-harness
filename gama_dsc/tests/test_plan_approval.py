"""Plan approval flow: exit_plan tool, /plan/<id>/reject|build endpoints, artifact storage."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g


@pytest.fixture
def plan_env(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "PLANS_DIR", str(tmp_path / "plans"))
    monkeypatch.setattr(g, "PLAN_MODES_FILE", str(tmp_path / "_plan_modes.json"))
    with g.PLAN_MODES_LOCK:
        saved_modes = dict(g.PLAN_MODES)
        g.PLAN_MODES.clear()
    with g._PLAN_BY_SID_LOCK:
        saved_by = dict(g._PLAN_BY_SID)
        g._PLAN_BY_SID.clear()
    try:
        yield tmp_path
    finally:
        with g.PLAN_MODES_LOCK:
            g.PLAN_MODES.clear()
            g.PLAN_MODES.update(saved_modes)
        with g._PLAN_BY_SID_LOCK:
            g._PLAN_BY_SID.clear()
            g._PLAN_BY_SID.update(saved_by)


def test_plan_make_stores_current_and_exit_plan_tool(plan_env):
    r = g._plan_make("sid-plan-1", "Fix the bug in parser and add tests")
    assert r.get("ok") is True
    pid, path = r["plan_id"], r["path"]
    cur = g._plan_current("sid-plan-1")
    assert cur and cur["plan_id"] == pid
    out = g._exit_plan({"sid": "sid-plan-1", "plan": "1. Inspect parser\n2. Add regression test"})
    assert out.get("ok") is True
    assert out["plan_id"] == pid and out["plan_path"] == path
    assert out["needs_approval"] is True and out["approval_required"] is True
    assert out["mode"] == "plan"
    txt = open(path, encoding="utf-8").read()
    assert "## Predlozeni plan (model)" in txt
    assert "1. Inspect parser" in txt and "2. Add regression test" in txt
    # exit_plan without existing artifact creates one
    out2 = g._exit_plan({"sid": "sid-plan-new", "plan": "Only step"})
    assert out2.get("ok") is True and out2["plan_id"]
    assert os_path_exists(out2["plan_path"])
    assert "Only step" in open(out2["plan_path"], encoding="utf-8").read()


def os_path_exists(p):
    import os
    return os.path.isfile(str(p))


def test_exit_plan_schema_and_not_blocked_by_plan_write_tools(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "PLANS_DIR", str(tmp_path / "plans"))
    with g._PLAN_BY_SID_LOCK:
        g._PLAN_BY_SID.clear()
    try:
        names = {(t.get("function") or {}).get("name") for t in (g.TOOLS or []) if isinstance(t, dict)}
        assert "exit_plan" in names
        assert "exit_plan" not in g.PLAN_WRITE_TOOLS
        # tool executes through the normal executor
        out = g.exec_tool_core("exit_plan", {"sid": "sid-exec-exit", "plan": "Plan from tool"})
        assert isinstance(out, dict) and out.get("ok") is True and out.get("needs_approval") is True
    finally:
        with g._PLAN_BY_SID_LOCK:
            g._PLAN_BY_SID.clear()


@pytest.fixture
def plan_server(plan_env, monkeypatch):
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


def _post_json(port, path, body):
    req = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (port, path),
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Token": "tok"},
    )
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def test_plan_build_reject_and_get_endpoints(plan_server, plan_env):
    sid = "sid-plan-http"
    mk = g._plan_make(sid, "Implement feature X")
    pid = mk["plan_id"]
    # GET plan text
    req = urllib.request.Request("http://127.0.0.1:%d/plan/%s" % (plan_server, pid),
                                 headers={"X-Token": "tok"})
    with urllib.request.urlopen(req, timeout=10) as r:
        data = json.loads(r.read().decode("utf-8"))
    assert data.get("ok") is True and "Implement feature X" in data.get("plan", "")
    # reject keeps plan mode
    rj = _post_json(plan_server, "/plan/%s/reject" % pid, {"sid": sid})
    assert rj.get("ok") is True and rj.get("approved") is False and rj.get("rejected") is True
    assert rj.get("mode") == "plan"
    assert g._plan_sid_mode(sid) == "plan"
    # build switches to act
    bd = _post_json(plan_server, "/plan/%s/build" % pid, {"sid": sid})
    assert bd.get("ok") is True and bd.get("approved") is True and bd.get("mode") == "act"
    assert g._plan_sid_mode(sid) == "act"
    # discard alias also rejects -> plan
    dc = _post_json(plan_server, "/plan/%s/discard" % pid, {"sid": sid})
    assert dc.get("ok") is True and dc.get("mode") == "plan"
    # missing plan -> 404
    with pytest.raises(urllib.error.HTTPError) as ei:
        _post_json(plan_server, "/plan/plan-missing-123/reject", {"sid": sid})
    assert ei.value.code == 404
