"""OpenCode 2.7 parity: gated code_mode internal API, subagent bg wait, compaction active work."""
import json
import sys
import threading
import time
from collections import deque
from types import SimpleNamespace

import gama_harness as g
import gama_permission_modes as pm


def _info(sid="sid-code", tok="owner-token-code"):
    return {"sid": sid, "owner_tok": tok, "tools": set(), "exp": time.time() + 600}


def _rules(monkeypatch, rules):
    monkeypatch.setattr(g, "_policy_load", lambda force=False: {"rules": rules})


# ------------------------- code_mode internal API -------------------------

def test_code_api_default_allow_health_and_jobs(monkeypatch):
    _rules(monkeypatch, [])
    monkeypatch.setattr(pm, "current_mode", lambda sid="": "yolo")
    st, out = g._code_api_exec(_info(), "GET", "/health", None)
    assert st == 200 and out.get("ok") is True
    st2, out2 = g._code_api_exec(_info("sid-x"), "GET", "opencode://jobs", None)
    assert st2 == 200 and out2.get("ok") is True
    assert "jobs" in out2 and "subagents" in out2 and "processes" in out2


def test_code_api_plan_mode_denies_by_default_but_allow_rule_overrides(monkeypatch):
    _rules(monkeypatch, [])
    monkeypatch.setattr(pm, "current_mode", lambda sid="": "plan")
    st, out = g._code_api_exec(_info(), "GET", "/health", None)
    assert st == 403 and out.get("denied") == "gama_api" and out.get("effect") == "deny"
    _rules(monkeypatch, [{"tool": "opencode_api", "pattern": "GET /jobs", "decision": "allow"}])
    monkeypatch.setattr(g, "_code_api_jobs_view", lambda info: {"jobs": [], "subagents": [], "processes": [], "agent_jobs": []})
    st2, out2 = g._code_api_exec(_info(), "GET", "/jobs", None)
    assert st2 == 200 and out2.get("ok") is True


def test_code_api_deny_and_ask_rule_precedence(monkeypatch):
    _rules(monkeypatch, [
        {"tool": "gama_api", "pattern": "POST /jobs/*", "decision": "deny"},
        {"tool": "gama_api", "pattern": "GET /mcp/servers", "decision": "ask"},
    ])
    monkeypatch.setattr(pm, "current_mode", lambda sid="": "yolo")
    st, out = g._code_api_exec(_info(), "POST", "/jobs/abc/cancel", {})
    assert st == 403 and out.get("effect") == "deny"
    st2, out2 = g._code_api_exec(_info(), "GET", "/mcp/servers", None)
    assert st2 == 403 and out2.get("effect") == "ask"


def test_code_api_rejects_invalid_path_and_traversal(monkeypatch):
    _rules(monkeypatch, [])
    monkeypatch.setattr(pm, "current_mode", lambda sid="": "yolo")
    st, out = g._code_api_exec(_info(), "GET", "/jobs/../session", None)
    assert st == 400 and out.get("ok") is False
    st2, out2 = g._code_api_exec(_info(), "GET", "gama://jobs/%2e%2e/session", None)
    assert st2 == 400 and out2.get("ok") is False
    st3, out3 = g._code_api_exec(_info(), "DELETE", "/jobs", None)
    assert st3 == 400 and out3.get("ok") is False
    st4, out4 = g._code_api_exec(_info(), "GET", "/unknown-endpoint", None)
    assert st4 == 404 and out4.get("ok") is False


def test_code_api_cancel_background_subagent_scoped(monkeypatch):
    _rules(monkeypatch, [])
    monkeypatch.setattr(pm, "current_mode", lambda sid="": "yolo")
    jid = "bg_test_opencode27"
    with g._BG_SUBS_LOCK:
        g._BG_SUBS[jid] = {"id": jid, "parent_sid": "sid-code", "sub_sid": "sub-fake-oc27",
                           "status": "running", "ts": time.time()}
    try:
        st, out = g._code_api_exec(_info("sid-code"), "GET", "/jobs", None)
        assert st == 200 and any(x.get("id") == jid for x in out.get("subagents") or [])
        st2, out2 = g._code_api_exec(_info("sid-code"), "POST", "/jobs/%s/cancel" % jid, {})
        assert st2 == 200 and out2.get("ok") is True and out2.get("status") == "cancelled"
        with g._BG_SUBS_LOCK:
            assert g._BG_SUBS[jid]["status"] == "cancelled"
        # other session cannot cancel it
        with g._BG_SUBS_LOCK:
            g._BG_SUBS[jid]["status"] = "running"
            g._BG_SUBS[jid]["parent_sid"] = "sid-other"
        st3, out3 = g._code_api_exec(_info("sid-code"), "POST", "/jobs/%s/cancel" % jid, {})
        assert st3 == 404 and out3.get("ok") is False
    finally:
        with g._BG_SUBS_LOCK:
            g._BG_SUBS.pop(jid, None)


def test_code_api_mcp_disconnect_and_servers(monkeypatch):
    _rules(monkeypatch, [])
    monkeypatch.setattr(pm, "current_mode", lambda sid="": "yolo")
    calls = []

    class FakeMgr:
        def disconnect(self, name):
            calls.append(name)
            return name == "srv1"

    monkeypatch.setattr(g, "_nt4_mcp_mgr", lambda timeout=2.0: FakeMgr())
    monkeypatch.setattr(g, "_mcp_is_mgr", lambda m: isinstance(m, FakeMgr))
    st, out = g._code_api_exec(_info(), "POST", "/mcp/servers/disconnect", {"server": "srv1"})
    assert st == 200 and out.get("ok") is True and out.get("disconnected") is True
    assert calls == ["srv1"]
    st2, out2 = g._code_api_exec(_info(), "POST", "/mcp/servers/disconnect", {"server": "nope"})
    assert st2 == 200 and out2.get("ok") is False and calls == ["srv1", "nope"]
    monkeypatch.setattr(g, "_nt4_mcp_admin", lambda args: {"ok": True, "servers": [], "seen": args})
    st3, out3 = g._code_api_exec(_info(), "GET", "/mcp/servers", None)
    assert st3 == 200 and out3.get("servers") == [] and out3.get("seen") == {"action": "list"}


def test_code_mode_token_stores_owner_and_header_exposes_api_helpers(monkeypatch):
    var = g._CUR_TOKEN_V.set("owner-token-123456")
    try:
        tok, allow = g._nt3_code_token_new(["fs_read"], "sid-tok")
        info = g._nt3_code_token_info(tok)
    finally:
        g._CUR_TOKEN_V.reset(var)
        with g._NT3_CODE_TOK_LOCK:
            g._NT3_CODE_TOKENS.pop(tok, None)
    assert info and info.get("owner_tok") == "owner-token-123456"
    assert "fs_read" in allow
    hdr = g._NT3_CODE_HEADER
    assert "def gama_api(" in hdr and "def api_fetch(" in hdr and "/code/api" in hdr
    # no direct internal token leak: helper uses the ephemeral code token env var
    assert 'X-Gama-Code-Token": _TOKEN' in hdr


# ------------------------- subagent background wait -------------------------

def test_subagent_wait_background_waits_for_process(monkeypatch):
    sid = "sub-wait-test-a"
    var = g._CUR_SID_V.set(sid)
    try:
        r = g._nt_spawn(argv=[sys.executable, "-c", "import time; time.sleep(0.35)"], env_clean=False)
    finally:
        g._CUR_SID_V.reset(var)
    assert r.get("ok") is True, r
    pid = r["pid"]
    try:
        t0 = time.time()
        out = g._subagent_wait_background(sid, start_ts=t0, timeout_s=4, poll_s=0.05)
        assert out["waited"] is True and out["waited_s"] >= 0.15
        assert out["pending"] == 0
        procs = [x for x in out["items"] if x.get("kind") == "process" and x.get("pid") == pid]
        assert procs and procs[0]["status"] == "exited"
    finally:
        with g._PROCS_LOCK:
            g._PROCS.pop(pid, None)


def test_subagent_wait_background_skips_persistent_process(monkeypatch):
    sid = "sub-wait-test-p"
    var = g._CUR_SID_V.set(sid)
    try:
        r = g._nt_spawn(argv=[sys.executable, "-c", "import time; time.sleep(0.6)"],
                        env_clean=False, persistent=True)
    finally:
        g._CUR_SID_V.reset(var)
    assert r.get("ok") is True, r
    pid = r["pid"]
    try:
        out = g._subagent_wait_background(sid, start_ts=time.time(), timeout_s=2, poll_s=0.05)
        assert out["waited"] is False and out["waited_s"] < 0.2
        assert any(x.get("kind") == "process" and x.get("persistent") is True
                   and x.get("status") == "persistent_skipped" for x in out["items"])
    finally:
        try:
            g._nt_process({"action": "kill", "pid": pid})
        except Exception:
            pass
        with g._PROCS_LOCK:
            g._PROCS.pop(pid, None)


def test_subagent_wait_background_waits_for_child_subagent():
    sid = "sub-wait-parent"
    bid = "bg_wait_child_test"
    with g._BG_SUBS_LOCK:
        g._BG_SUBS[bid] = {"id": bid, "parent_sid": sid, "sub_sid": "sub-child-x",
                           "status": "running", "ts": time.time(), "persistent": False}

    def _finish():
        time.sleep(0.2)
        with g._BG_SUBS_LOCK:
            g._BG_SUBS[bid].update({"status": "done", "ok": True, "say": "done"})

    th = threading.Thread(target=_finish, daemon=True)
    th.start()
    try:
        t0 = time.time()
        out = g._subagent_wait_background(sid, start_ts=t0, timeout_s=3, poll_s=0.05)
        th.join(timeout=2)
        assert out["waited"] is True and out["pending"] == 0
        subs = [x for x in out["items"] if x.get("kind") == "subagent" and x.get("id") == bid]
        assert subs and subs[0]["status"] == "done"
    finally:
        with g._BG_SUBS_LOCK:
            g._BG_SUBS.pop(bid, None)


def test_mcp_manager_disconnect_keeps_spec_for_restart():
    import gama_mcp_stdio as ms

    mgr = ms.MCPManager(servers=[])
    closed = {"v": False}

    class DummyClient:
        proc = None
        tools = []

        def _teardown_locked(self):
            closed["v"] = True

    mgr.servers["srv"] = DummyClient()
    mgr.tool_map["srv_tool"] = "srv"
    mgr._spec["srv"] = (["echo", "x"], {})
    assert mgr.disconnect("srv") is True
    assert "srv" not in mgr.servers and "srv_tool" not in mgr.tool_map
    assert closed["v"] is True
    assert "srv" in mgr._spec
    assert mgr.disconnect("srv") is True  # known spec remains, already disconnected
    assert mgr.disconnect("missing") is False


def test_subagent_result_shape_has_background_fields():
    src = __import__("pathlib").Path(__import__("gama_tool_subagent").__file__).read_text(encoding="utf-8")
    assert '"background": _bg_wait.get("items") or []' in src
    assert "_subagent_wait_background(sub_sid, start_ts=t0" in src
    assert "Background jobs finished before report" in src


# ------------------------- compaction active work -------------------------

def test_compact_active_work_and_hard_facts(monkeypatch):
    sid = "sid-compact-oc27"
    with g._ACTIVE_SUBS_LOCK:
        g._ACTIVE_SUBS["sub-comp-1"] = {"sub_sid": "sub-comp-1", "parent_sid": sid,
                                        "status": "running", "role": "explore", "description": "scan"}
    with g._BG_SUBS_LOCK:
        g._BG_SUBS["bg-comp-1"] = {"id": "bg-comp-1", "parent_sid": sid, "sub_sid": "sub-bg-1",
                                   "status": "running", "description": "background"}
    with g._BG_LOCK:
        g._BG_JOBS["job-comp-1"] = {"job_id": "job-comp-1", "sid": sid, "state": "running",
                                    "ts": time.time()}
    with g._PROCS_LOCK:
        g._PROCS[-99001] = {"pid": -99001, "sid": sid, "status": "running", "cmd": "pytest -q",
                            "t0": time.time(), "proc": None}
    try:
        act = g._compact_active_work(sid)
        assert any(x.get("sub_sid") == "sub-comp-1" for x in act["subagents"])
        assert any(x.get("id") == "bg-comp-1" for x in act["subagents"])
        assert any(x.get("id") == "job-comp-1" for x in act["jobs"])
        assert any(x.get("pid") == -99001 for x in act["processes"])
        hf = g._hard_facts(sid)
        assert "aktivan subagent:" in hf
        assert "aktivan background job:" in hf
        assert "aktivan proces: pid=-99001" in hf
    finally:
        with g._ACTIVE_SUBS_LOCK:
            g._ACTIVE_SUBS.pop("sub-comp-1", None)
        with g._BG_SUBS_LOCK:
            g._BG_SUBS.pop("bg-comp-1", None)
        with g._BG_LOCK:
            g._BG_JOBS.pop("job-comp-1", None)
        with g._PROCS_LOCK:
            g._PROCS.pop(-99001, None)


def test_compact_info_records_active_work(monkeypatch):
    sid = "sid-compact-full-oc27"
    msgs = [{"role": "user" if i % 2 == 0 else "assistant", "content": "msg %d" % i} for i in range(25)]
    with g.SESSIONS_LOCK:
        g.SESSIONS[sid] = deque(msgs, maxlen=g.HIST_MAX)
    with g._BG_SUBS_LOCK:
        g._BG_SUBS["bg-comp-full"] = {"id": "bg-comp-full", "parent_sid": sid,
                                      "sub_sid": "sub-bg-full", "status": "running", "ts": time.time()}
    monkeypatch.setattr(g, "_compact_summary_text", lambda old: ("sum", "fallback"))
    monkeypatch.setattr(g, "_compact_archive_add", lambda *a, **k: 0)
    monkeypatch.setattr(g, "_sess_persist", lambda *a, **k: None)
    monkeypatch.setattr(g, "_working_set", lambda *a, **k: "")
    monkeypatch.setitem(sys.modules, "gama_memory", SimpleNamespace(remember=lambda *a, **k: None))
    try:
        res = g._sess_compact(sid, force=True)
        assert res.get("ok") is True and res.get("compacted") is True, res
        with g.SESSIONS_LOCK:
            first = g.SESSIONS[sid][0]
        ci = first.get("compact_info") or {}
        assert ci.get("active", {}).get("subagents")
        assert any(x.get("id") == "bg-comp-full" for x in ci["active"]["subagents"])
        assert "aktivan subagent:" in first.get("content", "") or "TVRDI PODACI" in first.get("content", "")
    finally:
        with g.SESSIONS_LOCK:
            g.SESSIONS.pop(sid, None)
        with g._BG_SUBS_LOCK:
            g._BG_SUBS.pop("bg-comp-full", None)
