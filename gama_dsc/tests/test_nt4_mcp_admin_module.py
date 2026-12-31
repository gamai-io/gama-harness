"""Offline characterization tests for gama_nt4_mcp_admin (nt4_mcp_admin) and harness wrapper."""
import threading
import types

import pytest

import gama_nt4_mcp_admin as m
import gama_harness as g


class _Proc:
    def __init__(self, alive=True):
        self.alive = alive

    def poll(self):
        return None if self.alive else 1


class _Client:
    def __init__(self, alive=True, tools=None, noproc=False):
        if not noproc:
            self.proc = _Proc(alive)
        self.tools = tools


class _Mgr:
    def __init__(self, servers=None):
        self.servers = servers if servers is not None else {}


class _Clock:
    def __init__(self, t=1000.0):
        self.t = t
        self.sleeps = []

    def time(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s


def _make(mgr=None, state=None, disabled=None, save_ok=True, clock=None, rs_ts=0.0,
          is_mgr=None, reset_exc=None, mgr_seq=None):
    calls = {"apply": [], "save": [], "reset": [], "clear": 0, "mgr": [], "state": []}
    dis = list(disabled or [])
    clock = clock or _Clock()
    seq = list(mgr_seq) if mgr_seq is not None else None

    def _mgr_fn(timeout):
        calls["mgr"].append(timeout)
        if seq is not None:
            return seq.pop(0) if len(seq) > 1 else seq[0]
        return mgr

    def _state(mg):
        calls["state"].append(mg)
        s = state(mg) if callable(state) else (state or [])
        return s

    def _apply(mg):
        calls["apply"].append(mg)
        return 2

    def _save(path, data, mode):
        calls["save"].append((path, data, mode))
        if save_ok:
            dis[:] = list(data["disabled"])
        return save_ok

    def _reset(why):
        calls["reset"].append(why)
        if reset_exc:
            raise reset_exc

    def _clear():
        calls["clear"] += 1

    h = types.SimpleNamespace(
        _NT4_LCK={"mcp": threading.RLock()},
        _NT4_MCP_DIS="/tmp/_mcp_disabled.json",
        _NT4_MCP_RS={"ts": rs_ts},
        _clear_gw_cache=_clear,
        _mcp_is_mgr=is_mgr or (lambda x: isinstance(x, _Mgr)),
        _mcp_reset=_reset,
        _nt4_json_save=_save,
        _nt4_mcp_apply_disabled=_apply,
        _nt4_mcp_disabled=lambda: list(dis),
        _nt4_mcp_mgr=_mgr_fn,
        _nt4_mcp_state=_state,
        time=clock,
    )
    return h, calls, clock


# ---------- validation / manager ----------

def test_invalid_action():
    h, calls, _ = _make(_Mgr())
    r = m.nt4_mcp_admin(h, {"action": "bogus"})
    assert r == {"ok": False, "err": "action must be list|tools|restart|disable|enable"}
    assert calls["mgr"] == []


def test_manager_unavailable():
    h, calls, _ = _make(None)
    r = m.nt4_mcp_admin(h, {"action": "list"})
    assert r == {"ok": False, "err": "MCP manager is not available"}
    assert calls["mgr"] == [6.0]
    assert calls["apply"] == []


def test_default_action_is_list_and_case_insensitive():
    mg = _Mgr()
    h, calls, _ = _make(mg, state=[])
    assert m.nt4_mcp_admin(h, {})["ok"] is True
    assert m.nt4_mcp_admin(h, {"action": "  LIST "})["ok"] is True
    assert m.nt4_mcp_admin(h, {"action": None})["count"] == 0
    assert calls["apply"] == [mg, mg, mg]


# ---------- list ----------

def test_list_shape():
    st = [{"name": "a", "alive": True, "tools": 3}, {"name": "b", "alive": False, "tools": None},
          {"name": "c", "alive": 1, "tools": "4"}]
    h, _, _ = _make(_Mgr(), state=st, disabled=["z"])
    r = m.nt4_mcp_admin(h, {"action": "list"})
    assert r == {"ok": True, "servers": st, "count": 3, "alive": 2, "tools": 7, "disabled": ["z"]}


# ---------- tools ----------

def test_tools_requires_server():
    h, _, _ = _make(_Mgr())
    assert m.nt4_mcp_admin(h, {"action": "tools"}) == {"ok": False, "err": "server je obavezan"}


def test_tools_unknown_server_lists_names():
    h, _, _ = _make(_Mgr({"a": _Client()}), state=[{"name": "a"}, {"name": "b"}])
    r = m.nt4_mcp_admin(h, {"action": "tools", "server": "nope"})
    assert r == {"ok": False, "err": "unknown server: nope", "servers": ["a", "b"]}


def test_tools_listing_truncates_and_skips_non_dicts():
    tools = [{"name": "t1", "description": "d" * 300}, "junk", {"name": "t2"}, 5]
    h, _, _ = _make(_Mgr({"s": _Client(tools=tools)}))
    r = m.nt4_mcp_admin(h, {"action": "tools", "server": " s "})
    assert r["ok"] is True and r["server"] == "s" and r["count"] == 2
    assert r["tools"][0] == {"name": "t1", "description": "d" * 160}
    assert r["tools"][1] == {"name": "t2", "description": ""}


def test_tools_none_tools_attribute():
    h, _, _ = _make(_Mgr({"s": _Client(tools=None)}))
    r = m.nt4_mcp_admin(h, {"action": "tools", "server": "s"})
    assert r == {"ok": True, "server": "s", "tools": [], "count": 0}


# ---------- disable / enable ----------

def test_disable_requires_server():
    h, calls, _ = _make(_Mgr())
    r = m.nt4_mcp_admin(h, {"action": "disable"})
    assert r == {"ok": False, "err": "server je obavezan"}
    assert calls["save"] == []


def test_disable_adds_and_saves():
    mg = _Mgr()
    h, calls, _ = _make(mg, disabled=["x"])
    r = m.nt4_mcp_admin(h, {"action": "disable", "server": "s"})
    assert r == {"ok": True, "action": "disable", "server": "s", "disabled": ["x", "s"],
                 "dropped_now": 2, "reloaded": False}
    assert calls["save"] == [("/tmp/_mcp_disabled.json", {"disabled": ["x", "s"]}, 0o600)]
    assert calls["clear"] == 1
    assert calls["reset"] == []
    assert calls["apply"] == [mg, mg]


def test_disable_idempotent():
    h, calls, _ = _make(_Mgr(), disabled=["s"])
    r = m.nt4_mcp_admin(h, {"action": "disable", "server": "s"})
    assert r["disabled"] == ["s"]
    assert calls["save"][0][1] == {"disabled": ["s"]}


def test_save_failure():
    h, calls, _ = _make(_Mgr(), save_ok=False)
    r = m.nt4_mcp_admin(h, {"action": "disable", "server": "s"})
    assert r == {"ok": False, "err": "cannot write _mcp_disabled.json"}
    assert calls["clear"] == 0


def test_enable_removes_and_reloads():
    mg, mg2 = _Mgr(), _Mgr()
    h, calls, _ = _make(mgr_seq=[mg, mg2], disabled=["s", "t"])
    r = m.nt4_mcp_admin(h, {"action": "enable", "server": "s"})
    assert r == {"ok": True, "action": "enable", "server": "s", "disabled": ["t"],
                 "dropped_now": 2, "reloaded": True}
    assert calls["reset"] == ["mcp_enable"]
    assert calls["mgr"] == [6.0, 6.0]
    assert calls["apply"] == [mg, mg, mg2]
    assert calls["clear"] == 1


def test_enable_reload_manager_invalid():
    mg = _Mgr()
    h, calls, _ = _make(mgr_seq=[mg, None], disabled=["s"])
    r = m.nt4_mcp_admin(h, {"action": "enable", "server": "s"})
    assert r["ok"] is True and r["reloaded"] is False and r["disabled"] == []
    assert calls["clear"] == 1


def test_enable_reset_exception_swallowed():
    h, calls, _ = _make(_Mgr(), disabled=["s"], reset_exc=RuntimeError("boom"))
    r = m.nt4_mcp_admin(h, {"action": "enable", "server": "s"})
    assert r["ok"] is True and r["reloaded"] is False
    assert calls["clear"] == 1


# ---------- restart ----------

def test_restart_rate_limited():
    clock = _Clock(1000.0)
    h, calls, _ = _make(_Mgr({"s": _Client()}), clock=clock, rs_ts=980.0)
    r = m.nt4_mcp_admin(h, {"action": "restart", "server": "s"})
    assert r == {"ok": False, "err": "restart is allowed 1x/60s (wait 40s)"}
    assert calls["reset"] == []


def test_restart_requires_server():
    h, _, _ = _make(_Mgr())
    assert m.nt4_mcp_admin(h, {"action": "restart"}) == {"ok": False, "err": "server je obavezan"}


def test_restart_unknown_server():
    h, _, _ = _make(_Mgr({"a": _Client()}))
    assert m.nt4_mcp_admin(h, {"action": "restart", "server": "q"}) == {
        "ok": False, "err": "unknown server: q"}


@pytest.mark.parametrize("client", [_Client(alive=False), _Client(noproc=True)])
def test_restart_server_not_alive(client):
    h, calls, _ = _make(_Mgr({"s": client}))
    r = m.nt4_mcp_admin(h, {"action": "restart", "server": "s"})
    assert r == {"ok": False, "err": "server is not alive (restart requires a live server)", "server": "s"}
    assert h._NT4_MCP_RS["ts"] == 0.0
    assert calls["reset"] == []


def test_restart_success():
    clock = _Clock(5000.0)
    old, new = _Mgr({"s": _Client()}), _Mgr({"s": _Client()})
    state = lambda mg: [{"name": "s", "alive": mg is new, "tools": 2}, {"name": "o", "alive": False, "tools": 1}]
    h, calls, _ = _make(mgr_seq=[old, None, new], state=state, clock=clock)
    r = m.nt4_mcp_admin(h, {"action": "restart", "server": "s"})
    assert r["ok"] is True and r["restarted"] is True and r["alive"] is True
    assert r["server"] == "s" and r["count"] == 2 and r["alive_total"] == 1 and r["tools"] == 3
    assert r["err"] == ""
    assert h._NT4_MCP_RS["ts"] == 5000.0
    assert calls["reset"] == ["mcp_admin"]
    assert calls["mgr"] == [6.0, 2.0, 2.0]
    assert calls["clear"] == 1
    assert clock.sleeps == [1.0]


def test_restart_timeout_never_alive():
    clock = _Clock(100.0)
    old = _Mgr({"s": _Client()})
    new = _Mgr()
    h, calls, _ = _make(mgr_seq=[old, new], state=[{"name": "s", "alive": False, "tools": 0}], clock=clock)
    r = m.nt4_mcp_admin(h, {"action": "restart", "server": "s"})
    assert r["ok"] is False and r["alive"] is False and r["restarted"] is True
    assert r["err"] == "server nije ozivio u 45s"
    assert r["count"] == 1 and r["alive_total"] == 0
    assert len(clock.sleeps) >= 44
    assert calls["clear"] == 1


def test_restart_timeout_manager_never_valid():
    clock = _Clock(100.0)
    h, calls, _ = _make(mgr_seq=[_Mgr({"s": _Client()}), None], clock=clock)
    r = m.nt4_mcp_admin(h, {"action": "restart", "server": "s"})
    assert r["ok"] is False and r["servers"] == [] and r["count"] == 0
    assert r["alive_total"] == 0 and r["tools"] == 0


def test_restart_reset_exception():
    h, calls, _ = _make(_Mgr({"s": _Client()}), reset_exc=RuntimeError("x" * 300))
    r = m.nt4_mcp_admin(h, {"action": "restart", "server": "s"})
    assert r == {"ok": False, "err": "reset: " + "x" * 160}
    assert calls["clear"] == 0
    assert h._NT4_MCP_RS["ts"] == 1000.0


# ---------- wrapper ----------

def test_harness_wrapper_forwards(monkeypatch):
    seen = {}

    def fake(harness, args):
        seen["h"] = harness
        seen["a"] = args
        return {"ok": True, "sentinel": 1}

    monkeypatch.setattr(g, "_nt4_mcp_admin_core", fake)
    a = {"action": "list"}
    assert g._nt4_mcp_admin(a) == {"ok": True, "sentinel": 1}
    assert seen["h"] is g and seen["a"] is a


def test_harness_wrapper_real_invalid_action():
    assert g._nt4_mcp_admin({"action": "zzz"}) == {
        "ok": False, "err": "action must be list|tools|restart|disable|enable"}
