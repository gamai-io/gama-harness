"""Offline characterization tests for gama_code_api_cancel.code_api_cancel and harness wrapper g._code_api_cancel."""
import threading
import types

import gama_code_api_cancel as mod
import gama_harness as g


class _Time:
    def time(self):
        return 1234.9


class _Lock:
    """Counting lock."""

    def __init__(self):
        self.enters = 0
        self.held = False

    def __enter__(self):
        self.enters += 1
        self.held = True
        return self

    def __exit__(self, *a):
        self.held = False
        return False


def _ns(tmp_path, **kw):
    calls = {"stop_apply": [], "flag": [], "save": 0, "events": [], "proc": [], "jcancel": [], "jget": []}
    n = types.SimpleNamespace()
    n._BG_JOBS = {}
    n._BG_LOCK = _Lock()
    n._BG_SUBS = {}
    n._BG_SUBS_LOCK = _Lock()
    n._PROCS = {}
    n._PROCS_LOCK = _Lock()

    def _save():
        calls["save"] += 1
    n._bg_subs_save = _save

    def _proc(a):
        calls["proc"].append(a)
        return {"ok": True}
    n._nt_process = _proc
    n._stop_file = lambda sid: str(tmp_path / ("stop_%s" % sid))
    n._stop_flag_set = lambda s: calls["flag"].append(s)
    n.emit_event = lambda e: calls["events"].append(e)

    def _jc(i):
        calls["jcancel"].append(i)
        return {"ok": True, "id": i}
    n.job_cancel = _jc

    def _jg(i):
        calls["jget"].append(i)
        return {"ok": False}
    n.job_get = _jg
    n.stop_apply = lambda **k: calls["stop_apply"].append(k)
    n.time = _Time()
    for k, v in kw.items():
        setattr(n, k, v)
    n.calls = calls
    return n


def _run(n, jid, info=None):
    return mod.code_api_cancel(n, jid, info)


def test_empty_id(tmp_path):
    n = _ns(tmp_path)
    assert _run(n, "", {}) == {"ok": False, "err": "id is required"}
    assert _run(n, None, None) == {"ok": False, "err": "id is required"}
    assert _run(n, "   ", {}) == {"ok": False, "err": "id is required"}


def test_unknown_id(tmp_path):
    n = _ns(tmp_path)
    r = _run(n, "abc" + "x" * 100, {})
    assert r["ok"] is False and r["err"] == "unknown job id: " + ("abc" + "x" * 100)[:80]
    assert n.calls["jget"] == ["abc" + "x" * 100]


def test_subagent_cancel(tmp_path):
    n = _ns(tmp_path)
    n._BG_SUBS["s1"] = {"status": "running", "parent_sid": "P", "sub_sid": "SS"}
    r = _run(n, " s1 ", {"sid": "P"})
    assert r == {"ok": True, "id": "s1", "kind": "subagent", "status": "cancelled", "sub_sid": "SS"}
    rec = n._BG_SUBS["s1"]
    assert rec["status"] == "cancelled" and rec["ok"] is False and rec["cancelled"] is True
    assert rec["err"] == "cancelled via gama_api"
    assert n.calls["stop_apply"] == [{"sid": "SS"}]
    assert n.calls["flag"] == ["SS"]
    assert n.calls["save"] == 1
    assert n._BG_SUBS_LOCK.enters >= 2 and not n._BG_SUBS_LOCK.held


def test_subagent_no_sub_sid_and_no_scope(tmp_path):
    n = _ns(tmp_path)
    n._BG_SUBS["s1"] = {"status": "queued", "parent_sid": "any"}
    r = _run(n, "s1", None)
    assert r["ok"] and r["sub_sid"] == "" and r["status"] == "cancelled"
    assert n.calls["stop_apply"] == [] and n.calls["flag"] == [] and n.calls["save"] == 1


def test_subagent_other_session_and_finished(tmp_path):
    n = _ns(tmp_path)
    n._BG_SUBS["s1"] = {"status": "running", "parent_sid": "P"}
    assert _run(n, "s1", {"sid": "Q"}) == {"ok": False, "err": "job belongs to another session"}
    assert n._BG_SUBS["s1"]["status"] == "running"
    n._BG_SUBS["s2"] = {"status": "done", "parent_sid": "P"}
    assert _run(n, "s2", {"sid": "P"}) == {"ok": True, "id": "s2", "kind": "subagent",
                                           "status": "done", "note": "already finished"}
    assert n.calls["save"] == 0


def test_subagent_errors_swallowed_and_fatal(tmp_path):
    n = _ns(tmp_path)

    def boom(*a, **k):
        raise RuntimeError("x")
    n.stop_apply = boom
    n._stop_flag_set = boom
    n._bg_subs_save = boom
    n._BG_SUBS["s1"] = {"status": "starting", "parent_sid": "", "sub_sid": "S"}
    r = _run(n, "s1", {})
    assert r["ok"] and r["status"] == "cancelled"

    class BadLock:
        def __init__(self):
            self.n = 0

        def __enter__(self):
            self.n += 1
            if self.n == 2:
                raise ValueError("m" * 300)
            return self

        def __exit__(self, *a):
            return False
    n2 = _ns(tmp_path)
    n2._BG_SUBS_LOCK = BadLock()
    n2._BG_SUBS["s1"] = {"status": "running", "parent_sid": ""}
    r = _run(n2, "s1", {})
    assert r == {"ok": False, "err": "cancel subagent: " + "m" * 160}


def test_subs_lookup_exception_falls_through(tmp_path):
    n = _ns(tmp_path)

    class BadLock:
        def __enter__(self):
            raise RuntimeError("no")

        def __exit__(self, *a):
            return False
    n._BG_SUBS_LOCK = BadLock()
    n._BG_JOBS["j"] = {"state": "running", "sid": ""}
    r = _run(n, "j", {})
    assert r["kind"] == "chat" and r["status"] == "cancelled"


def test_bg_job_cancel(tmp_path):
    n = _ns(tmp_path)
    n._BG_JOBS["j1"] = {"state": "running", "sid": "S1"}
    r = _run(n, "j1", {"sid": "S1"})
    assert r == {"ok": True, "id": "j1", "kind": "chat", "status": "cancelled", "sid": "S1"}
    j = n._BG_JOBS["j1"]
    assert j["state"] == "cancelled" and j["err"] == "cancelled via gama_api" and j["ts_done"] == 1234.9
    assert (tmp_path / "stop_S1").read_text() == "1234"
    assert n.calls["events"] == [{"type": "bg_done", "job_id": "j1", "sid": "S1", "ok": False, "cancelled": True}]
    assert not n._BG_LOCK.held


def test_bg_job_no_sid_no_stop_file_or_event_sid(tmp_path):
    n = _ns(tmp_path)
    n._BG_JOBS["j1"] = {"state": "queued"}
    r = _run(n, "j1", {})
    assert r["sid"] == "" and r["status"] == "cancelled"
    assert list(tmp_path.iterdir()) == []
    assert n.calls["events"][0]["sid"] == ""


def test_bg_job_scope_finished_and_errors(tmp_path):
    n = _ns(tmp_path)
    n._BG_JOBS["j1"] = {"state": "running", "sid": "S1"}
    assert _run(n, "j1", {"sid": "S2"}) == {"ok": False, "err": "job belongs to another session"}
    n._BG_JOBS["j2"] = {"state": "done", "sid": "S1"}
    assert _run(n, "j2", {"sid": "S1"}) == {"ok": True, "id": "j2", "kind": "chat",
                                            "status": "done", "note": "already finished"}
    # stop file write failure and emit failure swallowed
    n._stop_file = lambda sid: str(tmp_path / "nodir" / "x")

    def bad(e):
        raise RuntimeError
    n.emit_event = bad
    r = _run(n, "j1", {"sid": "S1"})
    assert r["ok"] and r["status"] == "cancelled"


def test_bg_job_fatal_error(tmp_path):
    n = _ns(tmp_path)
    n._BG_JOBS["j1"] = {"state": "running", "sid": "S"}
    n.time = types.SimpleNamespace(time=lambda: (_ for _ in ()).throw(RuntimeError("tt")))
    r = _run(n, "j1", {})
    assert r == {"ok": False, "err": "cancel job: tt"}


def test_bg_job_non_dict_ignored(tmp_path):
    n = _ns(tmp_path)
    n._BG_JOBS["j1"] = "weird"
    r = _run(n, "j1", {})
    assert r["err"].startswith("unknown job id")


def test_job_api_cancel(tmp_path):
    n = _ns(tmp_path)
    n.job_get = lambda i: {"ok": True, "sid": "S"}
    r = _run(n, "7", {"sid": "S"})
    assert r == {"ok": True, "id": "7", "kind": "job"}
    assert n.calls["jcancel"] == ["7"]
    n.job_cancel = lambda i: {"ok": True, "kind": "custom"}
    assert _run(n, "7", {})["kind"] == "custom"


def test_job_api_scope_and_errors(tmp_path):
    n = _ns(tmp_path)
    n.job_get = lambda i: {"ok": True, "sid": "S"}
    assert _run(n, "7", {"sid": "T"}) == {"ok": False, "err": "job belongs to another session"}

    def bad(i):
        raise RuntimeError("cc")
    n.job_cancel = bad
    assert _run(n, "7", {"sid": "S"}) == {"ok": False, "err": "cancel job: cc"}
    # job_get raising falls through to process lookup
    n.job_get = bad
    assert _run(n, "7", {})["err"] == "no such process: 7"


def test_process_kill_prefixes(tmp_path):
    n = _ns(tmp_path)
    n._PROCS[42] = {"sid": "S"}
    for jid in ("42", "pid:42", "proc:42"):
        r = _run(n, jid, {"sid": "S"})
        assert r == {"ok": True, "kind": "process", "id": "42"}
    assert n.calls["proc"] == [{"action": "kill", "pid": 42}] * 3
    assert not n._PROCS_LOCK.held


def test_process_not_found_scope_and_errors(tmp_path):
    n = _ns(tmp_path)
    assert _run(n, "pid:9", {}) == {"ok": False, "err": "no such process: pid:9"}
    n._PROCS[9] = {"sid": "A"}
    assert _run(n, "9", {"sid": "B"}) == {"ok": False, "err": "process belongs to another session"}
    n._nt_process = lambda a: "str"
    assert _run(n, "9", {"sid": "A"}) == {"ok": False, "err": "kill failed"}
    n._nt_process = lambda a: {"ok": True, "kind": "k", "id": "i"}
    assert _run(n, "9", {}) == {"ok": True, "kind": "k", "id": "i"}

    def bad(a):
        raise RuntimeError("kk")
    n._nt_process = bad
    assert _run(n, "9", {}) == {"ok": False, "err": "cancel process: kk"}
    n._PROCS[8] = "notdict"
    assert _run(n, "8", {})["err"] == "no such process: 8"


def test_priority_subagent_over_job_and_proc(tmp_path):
    n = _ns(tmp_path)
    n._BG_SUBS["5"] = {"status": "running", "parent_sid": ""}
    n._BG_JOBS["5"] = {"state": "running", "sid": ""}
    n._PROCS[5] = {"sid": ""}
    assert _run(n, "5", {})["kind"] == "subagent"
    assert n._BG_JOBS["5"]["state"] == "running" and n.calls["proc"] == []


def test_wrapper_forwards(monkeypatch):
    seen = []

    def fake(h, jid, info):
        seen.append((h, jid, info))
        return {"fwd": 1}
    monkeypatch.setattr(g, "_code_api_cancel_core", fake)
    assert g._code_api_cancel("x", {"sid": "s"}) == {"fwd": 1}
    assert seen == [(g, "x", {"sid": "s"})]


def test_wrapper_live_empty_id():
    assert g._code_api_cancel("", {}) == {"ok": False, "err": "id is required"}
    assert g._code_api_cancel_core is mod.code_api_cancel
    assert isinstance(g._BG_SUBS_LOCK, type(threading.Lock())) or hasattr(g._BG_SUBS_LOCK, "__enter__")
