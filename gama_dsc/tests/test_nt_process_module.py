"""Offline characterization tests for gama_nt_process.nt_process and harness wrapper g._nt_process."""
import signal
import subprocess
import threading
import time as _time
import types

import pytest

import gama_nt_process as m
import gama_harness as g


class _SidV:
    def __init__(self, v=""):
        self._v = v

    def get(self):
        return self._v


class _Proc:
    def __init__(self, rc=None, wait_exc=None):
        self.returncode = rc
        self.wait_exc = wait_exc
        self.wait_calls = []

    def wait(self, timeout=None):
        self.wait_calls.append(timeout)
        if self.wait_exc:
            raise self.wait_exc
        return self.returncode


class _OS:
    """Fake os that delegates path ops to real os but records kill calls."""
    import os as _real

    def __init__(self, fail_pg=False, fail_kill=False, fail_all_after=None):
        self.calls = []
        self.fail_pg = fail_pg
        self.fail_kill = fail_kill
        self.path = self._real.path

    def getpgid(self, pid):
        if self.fail_pg:
            raise ProcessLookupError("nopg")
        return pid + 1000

    def killpg(self, pgid, sig):
        self.calls.append(("killpg", pgid, sig))

    def kill(self, pid, sig):
        self.calls.append(("kill", pid, sig))
        if self.fail_kill:
            raise PermissionError("denied " + "x" * 300)


class _Time:
    def __init__(self):
        self.now = 1000.0
        self.sleeps = []

    def time(self):
        return self.now

    def sleep(self, s):
        self.sleeps.append(s)
        self.now += s


def _ns(sid="", sid_attr="", procs=None, state=None, osmod=None, **kw):
    ns = types.SimpleNamespace()
    ns._CUR_SID = types.SimpleNamespace(v=sid_attr)
    ns._CUR_SID_V = _SidV(sid)
    ns._PROCS = procs if procs is not None else {}
    ns._PROCS_LOCK = threading.Lock()
    ns._nt_proc_log = lambda pid: "/nonexistent/proc_%d.log" % pid
    ns._nt_proc_state = state or (lambda r: r.get("status", "running"))
    ns.os = osmod or _OS()
    ns.subprocess = subprocess
    ns.time = _Time()
    for k, v in kw.items():
        setattr(ns, k, v)
    return ns


# ---------- validation ----------

def test_invalid_action():
    assert m.nt_process(_ns(), {"action": "bogus"}) == {"ok": False, "err": "action must be list|output|wait|kill"}


@pytest.mark.parametrize("pid", [None, "abc", "", [], {}])
def test_pid_required(pid):
    r = m.nt_process(_ns(), {"action": "kill", "pid": pid})
    assert r == {"ok": False, "err": "pid is required (number from action=list)"}


def test_missing_pid_key():
    r = m.nt_process(_ns(), {"action": "output"})
    assert r["ok"] is False and "pid is required" in r["err"]


def test_unknown_pid():
    r = m.nt_process(_ns(), {"action": "output", "pid": 5})
    assert r["ok"] is False and "pid 5 not in harness registry" in r["err"]


def test_pid_string_numeric_coerced():
    ns = _ns(procs={7: {"pid": 7, "status": "exited"}})
    r = m.nt_process(ns, {"action": "output", "pid": "7"})
    assert r["err"].startswith("no log for pid 7")


# ---------- list ----------

def test_list_empty_default_action():
    assert m.nt_process(_ns(), {}) == {"ok": True, "count": 0, "processes": []}


def test_list_none_action_defaults_and_ls_alias():
    for a in (None, "LS", " List "):
        assert m.nt_process(_ns(), {"action": a})["ok"] is True


def test_list_shape_sorted_and_age():
    procs = {
        1: {"pid": 1, "cmd": "b", "start": "s1", "t0": 990.0, "rc": None, "log": "l1", "status": "running"},
        2: {"pid": 2, "cmd": "a", "start": "s2", "t0": 900.0, "rc": 0, "log": "l2", "status": "exited"},
        3: {"pid": 3, "cmd": "c"},
    }
    r = m.nt_process(_ns(procs=procs), {"action": "list"})
    assert r["ok"] and r["count"] == 3
    # t0 missing -> 0 -> first
    assert [p["pid"] for p in r["processes"]] == [3, 2, 1]
    p2 = r["processes"][1]
    assert p2 == {"pid": 2, "cmd": "a", "start": "s2", "status": "exited", "rc": 0,
                  "log": "l2", "age_s": 100}
    assert r["processes"][0]["age_s"] == 0
    assert r["processes"][2]["age_s"] == 10


def test_list_filters_by_session():
    procs = {
        1: {"pid": 1, "sid": "A"},
        2: {"pid": 2, "sid": "B"},
        3: {"pid": 3},
    }
    r = m.nt_process(_ns(sid="A", procs=procs), {"action": "list"})
    assert sorted(p["pid"] for p in r["processes"]) == [1, 3]


def test_list_no_session_sees_all():
    procs = {1: {"pid": 1, "sid": "A"}, 2: {"pid": 2, "sid": "B"}}
    assert m.nt_process(_ns(procs=procs), {})["count"] == 2


def test_sid_fallback_to_cur_sid_attr_and_exception():
    procs = {1: {"pid": 1, "sid": "A"}, 2: {"pid": 2, "sid": "B"}}
    r = m.nt_process(_ns(sid="", sid_attr="B", procs=procs), {})
    assert [p["pid"] for p in r["processes"]] == [2]

    ns = _ns(procs=procs)

    class Bad:
        def get(self):
            raise RuntimeError("x")
    ns._CUR_SID_V = Bad()
    assert m.nt_process(ns, {})["count"] == 2  # sid -> "" => all mine


# ---------- ownership ----------

@pytest.mark.parametrize("act", ["output", "wait", "kill"])
def test_other_session_pid_rejected(act):
    ns = _ns(sid="A", procs={9: {"pid": 9, "sid": "B"}})
    r = m.nt_process(ns, {"action": act, "pid": 9})
    assert r == {"ok": False, "err": "pid 9 pripada drugoj sesiji"}
    assert ns.os.calls == []


def test_own_session_pid_allowed():
    ns = _ns(sid="A", procs={9: {"pid": 9, "sid": "A", "status": "exited"}})
    r = m.nt_process(ns, {"action": "wait", "pid": 9})
    assert r["status"] == "exited"


# ---------- output ----------

def test_output_tail_and_shape(tmp_path):
    log = tmp_path / "p.log"
    log.write_text("\n".join("line%d" % i for i in range(10)), encoding="utf-8")
    ns = _ns(procs={4: {"pid": 4, "log": str(log), "rc": 3, "status": "exited"}})
    r = m.nt_process(ns, {"action": "output", "pid": 4, "tail": 3})
    assert r == {"ok": True, "pid": 4, "status": "exited", "rc": 3, "lines": 10,
                 "tail": "line7\nline8\nline9", "log": str(log)}


def test_output_default_tail_100(tmp_path):
    log = tmp_path / "p.log"
    log.write_text("\n".join(str(i) for i in range(150)))
    ns = _ns(procs={4: {"pid": 4, "log": str(log)}})
    r = m.nt_process(ns, {"action": "output", "pid": 4})
    assert r["lines"] == 150 and len(r["tail"].splitlines()) == 100
    assert r["tail"].splitlines()[0] == "50"


@pytest.mark.parametrize("tail,expect", [(0, 100), (-5, 1), ("x", 100), (None, 100), (99999, 5000), ("2", 2)])
def test_output_tail_clamping(tmp_path, tail, expect):
    log = tmp_path / "p.log"
    log.write_text("\n".join(str(i) for i in range(6000)))
    ns = _ns(procs={4: {"pid": 4, "log": str(log)}})
    r = m.nt_process(ns, {"action": "output", "pid": 4, "tail": tail})
    assert len(r["tail"].splitlines()) == expect


def test_output_empty_log(tmp_path):
    log = tmp_path / "e.log"
    log.write_text("")
    ns = _ns(procs={4: {"pid": 4, "log": str(log)}})
    r = m.nt_process(ns, {"action": "output", "pid": 4})
    assert r["lines"] == 0 and r["tail"] == "" and r["ok"] is True


def test_output_invalid_utf8_replaced(tmp_path):
    log = tmp_path / "b.log"
    log.write_bytes(b"ok\xff\xfeend\n")
    ns = _ns(procs={4: {"pid": 4, "log": str(log)}})
    r = m.nt_process(ns, {"action": "output", "pid": 4})
    assert r["ok"] and "�" in r["tail"] and r["tail"].endswith("end")


def test_output_missing_log_uses_default_path():
    ns = _ns(procs={4: {"pid": 4}})
    r = m.nt_process(ns, {"action": "output", "pid": 4})
    assert r == {"ok": False, "err": "no log for pid 4: /nonexistent/proc_4.log"}


def test_output_default_log_fallback_used(tmp_path):
    log = tmp_path / "d.log"
    log.write_text("hi")
    ns = _ns(procs={4: {"pid": 4}})
    ns._nt_proc_log = lambda pid: str(log)
    r = m.nt_process(ns, {"action": "output", "pid": 4})
    assert r["tail"] == "hi" and r["log"] == str(log)


def test_output_read_error(tmp_path):
    # a directory exists but cannot be opened for reading
    ns = _ns(procs={4: {"pid": 4, "log": str(tmp_path)}})
    r = m.nt_process(ns, {"action": "output", "pid": 4})
    assert r["ok"] is False and r["err"].startswith("log read: ")


# ---------- wait ----------

def test_wait_with_proc_success():
    p = _Proc(rc=0)
    rec = {"pid": 5, "proc": p, "status": "exited", "log": "L"}
    r = m.nt_process(_ns(procs={5: rec}), {"action": "wait", "pid": 5, "timeout": 7})
    assert r == {"ok": True, "pid": 5, "status": "exited", "rc": 0, "waited_s": 0, "log": "L"}
    assert p.wait_calls == [7]
    assert rec["rc"] == 0


def test_wait_nonzero_rc_not_ok():
    p = _Proc(rc=2)
    rec = {"pid": 5, "proc": p, "status": "exited"}
    r = m.nt_process(_ns(procs={5: rec}), {"action": "wait", "pid": 5})
    assert r["ok"] is False and r["rc"] == 2 and rec["rc"] == 2
    assert p.wait_calls == [30]


@pytest.mark.parametrize("tmo,expect", [(0, 30), (-3, 1), ("bad", 30), (999, 120), ("5", 5)])
def test_wait_timeout_clamping(tmo, expect):
    p = _Proc(rc=0)
    m.nt_process(_ns(procs={5: {"pid": 5, "proc": p, "status": "exited"}}),
                 {"action": "wait", "pid": 5, "timeout": tmo})
    assert p.wait_calls == [expect]


def test_wait_timeout_expired():
    p = _Proc(wait_exc=subprocess.TimeoutExpired("x", 1))
    rec = {"pid": 5, "proc": p, "status": "exited", "log": "L"}
    r = m.nt_process(_ns(procs={5: rec}), {"action": "wait", "pid": 5})
    assert r == {"ok": True, "pid": 5, "status": "running", "timeout": True,
                 "waited_s": 0, "log": "L"}


def test_wait_still_running_after_proc_wait():
    p = _Proc(rc=None)
    rec = {"pid": 5, "proc": p, "status": "running"}
    r = m.nt_process(_ns(procs={5: rec}), {"action": "wait", "pid": 5})
    assert r["timeout"] is True and r["status"] == "running"


def test_wait_generic_error():
    p = _Proc(wait_exc=OSError("boom"))
    r = m.nt_process(_ns(procs={5: {"pid": 5, "proc": p}}), {"action": "wait", "pid": 5})
    assert r == {"ok": False, "err": "wait: boom"}


def test_wait_without_proc_polls_until_done():
    rec = {"pid": 5, "status": "running", "rc": 0}
    ns = _ns(procs={5: rec})
    n = {"i": 0}

    def state(r):
        n["i"] += 1
        return "running" if n["i"] < 4 else "exited"
    ns._nt_proc_state = state
    r = m.nt_process(ns, {"action": "wait", "pid": 5, "timeout": 10})
    assert r["ok"] is True and r["status"] == "exited" and r["rc"] == 0
    assert ns.time.sleeps and all(s == 0.2 for s in ns.time.sleeps)


def test_wait_without_proc_times_out():
    rec = {"pid": 5, "status": "running"}
    ns = _ns(procs={5: rec})
    r = m.nt_process(ns, {"action": "wait", "pid": 5, "timeout": 1})
    assert r["timeout"] is True and r["status"] == "running" and r["waited_s"] >= 1


def test_wait_proc_returncode_overrides_rec_rc():
    p = _Proc(rc=4)
    rec = {"pid": 5, "proc": p, "status": "exited", "rc": 0}
    r = m.nt_process(_ns(procs={5: rec}), {"action": "wait", "pid": 5})
    assert r["rc"] == 4 and rec["rc"] == 4 and r["ok"] is False


# ---------- kill ----------

def test_kill_sigterm_success():
    p = _Proc(rc=-15)
    rec = {"pid": 6, "proc": p, "status": "exited", "log": "L", "rc": -15}
    ns = _ns(procs={6: rec})
    r = m.nt_process(ns, {"action": "kill", "pid": 6})
    assert r == {"ok": True, "pid": 6, "signal": "SIGTERM", "status": "killed", "rc": -15, "log": "L"}
    assert ns.os.calls == [("killpg", 1006, signal.SIGTERM)]
    assert p.wait_calls == [3]
    assert rec["status"] == "killed"


def test_kill_falls_back_to_os_kill_when_no_pgid():
    ns = _ns(procs={6: {"pid": 6, "status": "exited"}}, osmod=_OS(fail_pg=True))
    r = m.nt_process(ns, {"action": "kill", "pid": 6})
    assert r["ok"] and ns.os.calls == [("kill", 6, signal.SIGTERM)]


def test_kill_error_truncated():
    ns = _ns(procs={6: {"pid": 6}}, osmod=_OS(fail_pg=True, fail_kill=True))
    r = m.nt_process(ns, {"action": "kill", "pid": 6})
    assert r["ok"] is False and r["err"].startswith("kill: denied ")
    assert len(r["err"]) == len("kill: ") + 160


def test_kill_escalates_to_sigkill():
    p = _Proc(wait_exc=subprocess.TimeoutExpired("x", 3))
    rec = {"pid": 6, "proc": p, "status": "running"}
    ns = _ns(procs={6: rec})
    # state stays "running" until rec["status"] is set to killed
    r = m.nt_process(ns, {"action": "kill", "pid": 6})
    assert r["signal"] == "SIGKILL" and r["status"] == "killed" and r["ok"]
    assert ns.os.calls == [("killpg", 1006, signal.SIGTERM), ("killpg", 1006, signal.SIGKILL)]
    assert p.wait_calls == [3, 3]


def test_kill_sigkill_failure():
    class OS2(_OS):
        def kill(self, pid, sig):
            self.calls.append(("kill", pid, sig))
            if sig == signal.SIGKILL:
                raise PermissionError("nope")

    osm = OS2(fail_pg=True)
    rec = {"pid": 6, "status": "running"}
    r = m.nt_process(_ns(procs={6: rec}, osmod=osm), {"action": "kill", "pid": 6})
    assert r == {"ok": False, "err": "kill -9: nope"}
    assert rec["status"] == "running"  # not marked killed


def test_kill_without_proc_object():
    rec = {"pid": 6, "status": "exited"}
    ns = _ns(procs={6: rec})
    r = m.nt_process(ns, {"action": "kill", "pid": 6})
    assert r["ok"] and r["signal"] == "SIGTERM" and rec["status"] == "killed"


# ---------- wrapper ----------

def test_wrapper_forwards_harness_module(monkeypatch):
    seen = {}

    def fake(h, a):
        seen["h"], seen["a"] = h, a
        return {"ok": "fwd"}
    monkeypatch.setattr(g, "_nt_process_core", fake)
    args = {"action": "list"}
    assert g._nt_process(args) == {"ok": "fwd"}
    assert seen["h"] is g and seen["a"] is args


def test_wrapper_live_list_uses_harness_registry(monkeypatch):
    monkeypatch.setattr(g, "_PROCS", {})
    r = g._nt_process({"action": "list"})
    assert r == {"ok": True, "count": 0, "processes": []}


def test_wrapper_live_unknown_pid(monkeypatch):
    monkeypatch.setattr(g, "_PROCS", {})
    r = g._nt_process({"action": "output", "pid": 999999})
    assert r["ok"] is False and "not in harness registry" in r["err"]


def test_module_depends_on_harness_attrs():
    for n in ("_CUR_SID", "_CUR_SID_V", "_PROCS", "_PROCS_LOCK", "_nt_proc_log",
              "_nt_proc_state", "os", "subprocess", "time"):
        assert hasattr(g, n), n
