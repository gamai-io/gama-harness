"""Offline characterization tests for gama_code_api_exec and the harness wrapper."""
import sys
import threading
import types
import urllib.parse

import pytest

import gama_code_api
import gama_code_api_exec as M


class FakeMgr:
    def __init__(self, disc_result=True, has_disc=True):
        self.disc_result = disc_result
        self.disconnected = []
        if has_disc:
            self.disconnect = self._disc

    def _disc(self, name):
        self.disconnected.append(name)
        return self.disc_result

    def defs(self):
        return [{"function": {"name": "a__x"}}, {"function": {}}, {"function": {"name": "b__y"}}]

    def resources_list(self, timeout=10):
        return {"ok": True, "resources": ["r1"]}


def _raiser(msg):
    def f(*a, **k):
        raise RuntimeError(msg)
    return f


def make_h():
    h = types.SimpleNamespace()
    h.SESSIONS = {"s1": [{"role": "user", "content": "hi"},
                         "junk",
                         {"role": "assistant", "content": "yo", "tool_calls": [1]}]}
    h.SESSIONS_LOCK = threading.RLock()
    h.SESS_META = {"s1": {"ts": 1, "name": "N", "secret": "x"}}
    h.cleared = []
    h.cancelled = []
    h._clear_gw_cache = lambda: h.cleared.append(1)
    h._code_api_cancel = lambda jid, info: (h.cancelled.append(jid) or {"ok": bool(jid), "id": jid})
    h._code_api_jobs_view = lambda info: {"jobs": [{"id": "j1"}], "subagents": [{"id": "sa1"}],
                                          "processes": [], "agent_jobs": [{"id": "aj1"}]}
    h._health_ident = lambda: {"ident": "gama"}
    h.mgr = FakeMgr()
    h._mcp_is_mgr = lambda m: m is not None
    h.admin_calls = []
    h._nt4_mcp_admin = lambda a: (h.admin_calls.append(a) or {"ok": True, "echo": a})
    h._nt4_mcp_mgr = lambda t: h.mgr
    h._policy_load = lambda: {"rules": []}
    h._redact_secrets = lambda s: s.replace("hi", "[R]")
    h._sess_can_access = lambda sid, tok, flag: True
    h._sessions_rows = lambda flag, tok: [{"sid": "s1"}]
    h._sid_ok = lambda s: bool(s) and s.isalnum()
    h.urllib = urllib
    return h


@pytest.fixture
def h():
    return make_h()


INFO = {"sid": "s1", "owner_tok": "tok"}


def run(h, method, path, body=None, info=INFO):
    return M.code_api_exec(h, info, method, path, body=body)


def test_health(h):
    assert run(h, "GET", "/health") == (200, {"ok": True, "ident": "gama"})


def test_health_ident_error(h):
    h._health_ident = _raiser("x")
    assert run(h, "GET", "/health") == (200, {"ok": True})


def test_virtual_urls(h):
    assert run(h, "GET", "gama:///health")[0] in (200, 400)
    st, out = run(h, "GET", "opencode://bad host")
    assert st == 400 and out["ok"] is False


def test_invalid_request_method(h):
    st, out = run(h, "DELETE", "/health")
    assert st == 400 and out["denied"] == "invalid_request"


def test_none_method_defaults_get(h):
    assert run(h, None, "/health")[0] == 200


def test_unknown_404(h):
    st, out = run(h, "GET", "/nope")
    assert st == 404 and out["method"] == "GET" and out["path"] == "/nope"
    assert "unknown gama_api endpoint" in out["err"]
    assert run(h, "POST", "/health")[0] == 404


def test_policy_deny(h):
    h._policy_load = lambda: {"rules": [{"tool": "gama_api", "pattern": "GET /health", "decision": "deny"}]}
    st, out = run(h, "GET", "/health")
    assert st == 403 and out["denied"] == "gama_api" and out["path"] == "/health"


def test_policy_load_exception_ignored(h):
    h._policy_load = _raiser("p")
    assert run(h, "GET", "/health")[0] == 200


def test_check_monkeypatched_denied(h, monkeypatch):
    monkeypatch.setattr(gama_code_api, "check", lambda *a, **k: {"allow": False, "reason": "why"})
    st, out = run(h, "GET", "/health")
    assert st == 403 and out["err"] == "why" and out["effect"] == "deny" and out["rule"] == ""


def test_mode_passed(h, monkeypatch):
    import gama_permission_modes as PM
    seen = {}
    monkeypatch.setattr(PM, "current_mode", lambda sid: "plan")
    monkeypatch.setattr(gama_code_api, "check",
                        lambda m, p, r, mode="x": seen.update(mode=mode) or {"allow": True})
    run(h, "GET", "/health")
    assert seen["mode"] == "plan"


def test_mode_exception_falls_to_default(h, monkeypatch):
    import gama_permission_modes as PM
    monkeypatch.setattr(PM, "current_mode", _raiser("m"))
    seen = {}
    monkeypatch.setattr(gama_code_api, "check",
                        lambda m, p, r, mode="x": seen.update(mode=mode) or {"allow": True})
    run(h, "GET", "/health")
    assert seen["mode"] == "default"


def test_module_unavailable(h, monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_code_api", None)
    st, out = run(h, "GET", "/health")
    assert st == 500 and "unavailable" in out["err"]


def test_sessions(h):
    st, out = run(h, "GET", "/sessions")
    assert st == 200 and out["count"] == 1 and out["sessions"] == [{"sid": "s1"}]


def test_sessions_cap_and_error(h):
    h._sessions_rows = lambda f, t: [{"i": i} for i in range(300)]
    out = run(h, "GET", "/sessions")[1]
    assert out["total"] == 300 and len(out["sessions"]) == 200
    h._sessions_rows = _raiser("bad")
    st, out = run(h, "GET", "/sessions")
    assert st == 500 and out["err"] == "sessions: bad"


def test_error_message_truncated(h):
    h._sessions_rows = _raiser("x" * 500)
    assert len(run(h, "GET", "/sessions")[1]["err"]) == len("sessions: ") + 160


def test_session_ok(h):
    st, out = run(h, "GET", "/session?sid=s1")
    assert st == 200 and out["sid"] == "s1" and out["count"] == 2
    assert out["messages"][0] == {"role": "user", "content": "[R]"}
    assert out["messages"][1]["tool_calls"] is True
    assert out["meta"] == {"ts": 1, "name": "N"}


def test_session_invalid_sid(h):
    assert run(h, "GET", "/session")[0] == 400
    assert run(h, "GET", "/session?sid=a-b")[1]["err"] == "invalid sid"


def test_session_scoped_to_sid(h):
    st, out = run(h, "GET", "/session?sid=other")
    assert st == 403 and "scoped" in out["err"]


def test_session_access_denied(h):
    h._sess_can_access = lambda *a: False
    st, out = run(h, "GET", "/session?sid=s1", info={})
    assert st == 403 and out["err"] == "session access denied"


def test_session_truncation_and_error(h):
    h.SESSIONS["s1"] = [{"role": "user", "content": "x" * 9000}] * 60
    out = run(h, "GET", "/session?sid=s1")[1]
    assert out["count"] == 50 and len(out["messages"][0]["content"]) == 8000
    h._sess_can_access = _raiser("zz")
    st, out = run(h, "GET", "/session?sid=s1")
    assert st == 500 and out["err"] == "session: zz"


def test_session_missing_has_empty(h):
    h.SESSIONS.pop("s1")
    h.SESS_META.pop("s1")
    out = run(h, "GET", "/session?sid=s1")[1]
    assert out["messages"] == [] and out["meta"] == {}


def test_jobs_list(h):
    for p in ("/jobs", "/bgjobs"):
        st, out = run(h, "GET", p)
        assert st == 200 and out["ok"] and len(out["jobs"]) == 1 and "agent_jobs" in out


def test_jobs_query_id(h):
    st, out = run(h, "GET", "/jobs?id=sa1")
    assert st == 200 and out["job"] == {"id": "sa1"} and out["findings"] == [{"id": "sa1"}]
    st, out = run(h, "GET", "/jobs?id=zzz")
    assert st == 404 and out["err"] == "no job: zzz"


def test_jobs_path_id(h):
    st, out = run(h, "GET", "/jobs/aj1")
    assert st == 200 and out["job"]["id"] == "aj1"
    assert run(h, "GET", "/jobs/nope")[0] == 404
    assert run(h, "GET", "/jobs/a/b")[0] == 404


def test_jobs_errors(h):
    h._code_api_jobs_view = _raiser("jj")
    assert run(h, "GET", "/jobs")[1]["err"] == "jobs: jj"
    assert run(h, "GET", "/jobs/x") == (500, {"ok": False, "err": "job: jj"})


def test_cancel_body_id(h):
    st, out = run(h, "POST", "/jobs/cancel", body={"id": " j1 "})
    assert st == 200 and h.cancelled == ["j1"]


def test_cancel_path_id(h):
    st, out = run(h, "POST", "/jobs/my%20job/cancel")
    assert st == 200 and h.cancelled == ["my job"]


def test_cancel_missing_404(h):
    st, out = run(h, "POST", "/jobs/cancel")
    assert st == 404 and h.cancelled == [""]
    assert run(h, "POST", "/jobs/cancel", body="notadict")[0] == 404


def test_cancel_get_not_routed(h):
    run(h, "GET", "/jobs/cancel")
    assert h.cancelled == []


def test_mcp_servers(h):
    st, out = run(h, "GET", "/mcp/servers")
    assert st == 200 and h.admin_calls == [{"action": "list"}]
    h._nt4_mcp_admin = _raiser("m")
    assert run(h, "GET", "/mcp/servers") == (500, {"ok": False, "err": "mcp/servers: m"})


def test_mcp_tools(h):
    st, out = run(h, "GET", "/mcp/tools")
    assert st == 200 and out == {"ok": True, "tools": ["a__x", "b__y"], "count": 2}
    run(h, "GET", "/mcp/tools?server=srv")
    assert h.admin_calls[-1] == {"action": "tools", "server": "srv"}
    h.mgr = None
    assert run(h, "GET", "/mcp/tools")[1]["err"] == "MCP manager is not available"
    h._nt4_mcp_mgr = _raiser("t")
    assert run(h, "GET", "/mcp/tools")[1]["err"] == "mcp/tools: t"


def test_mcp_resources(h):
    assert run(h, "GET", "/mcp/resources") == (200, {"ok": True, "resources": ["r1"]})
    h.mgr.resources_list = lambda timeout=10: ["a"]
    assert run(h, "GET", "/mcp/resources")[1] == {"ok": True, "resources": ["a"]}
    h.mgr = None
    assert run(h, "GET", "/mcp/resources")[0] == 200
    h._nt4_mcp_mgr = _raiser("r")
    assert run(h, "GET", "/mcp/resources")[1]["err"] == "mcp/resources: r"


@pytest.mark.parametrize("act", ["enable", "disable", "restart"])
def test_mcp_admin_actions(h, act):
    st, out = run(h, "POST", "/mcp/servers/" + act, body={"server": "s"})
    assert st == 200 and h.admin_calls == [{"action": act, "server": "s"}]


def test_mcp_action_name_and_query_fallback(h):
    run(h, "POST", "/mcp/servers/enable", body={"name": "n"})
    assert h.admin_calls[-1]["server"] == "n"
    run(h, "POST", "/mcp/servers/enable?server=q")
    assert h.admin_calls[-1]["server"] == "q"


def test_mcp_action_missing_server_and_error(h):
    st, out = run(h, "POST", "/mcp/servers/restart")
    assert st == 400 and out["err"] == "server is required"
    h._nt4_mcp_admin = _raiser("e")
    assert run(h, "POST", "/mcp/servers/restart", body={"server": "s"}) == (
        500, {"ok": False, "err": "mcp restart: e"})


def test_mcp_disconnect(h):
    st, out = run(h, "POST", "/mcp/servers/disconnect", body={"server": "s"})
    assert st == 200 and out == {"ok": True, "server": "s", "disconnected": True, "err": ""}
    assert h.mgr.disconnected == ["s"] and h.cleared == [1]


def test_mcp_disconnect_unknown_and_cache_clear_error(h):
    h.mgr = FakeMgr(disc_result=False)
    h._clear_gw_cache = _raiser("c")
    st, out = run(h, "POST", "/mcp/servers/disconnect", body={"server": "s"})
    assert st == 200 and out["ok"] is False and out["err"] == "unknown server: s"


def test_mcp_disconnect_unavailable_unsupported_error(h):
    body = {"server": "s"}
    h.mgr = None
    assert run(h, "POST", "/mcp/servers/disconnect", body=body)[1]["err"] == "MCP manager is not available"
    h.mgr = FakeMgr(has_disc=False)
    assert run(h, "POST", "/mcp/servers/disconnect", body=body)[1]["err"] == "disconnect not supported"
    h._nt4_mcp_mgr = _raiser("d")
    assert run(h, "POST", "/mcp/servers/disconnect", body=body) == (
        500, {"ok": False, "err": "mcp disconnect: d"})


def test_wrapper_forwards_body(monkeypatch):
    import gama_harness as GH
    seen = {}

    def fake(harness, info, method, raw_path, body=None):
        seen.update(harness=harness, info=info, method=method, path=raw_path, body=body)
        return 200, {"ok": True}
    monkeypatch.setattr(GH, "_code_api_exec_core", fake)
    assert GH._code_api_exec({"sid": "a"}, "POST", "/x", body={"k": 1}) == (200, {"ok": True})
    assert seen["harness"] is GH and seen["body"] == {"k": 1} and seen["method"] == "POST"
    GH._code_api_exec({}, "GET", "/y")
    assert seen["body"] is None and seen["path"] == "/y"
