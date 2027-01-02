"""Batch 191 offline tests: killable POSIX process-group subagent worker."""
import contextvars
import os
import pathlib
import signal
import threading
import time
import types

import pytest

from gama_core.agent import cancel_token
from gama_core.agent import subagent_proc as sp
from gama_core.agent import subagent_worker as sw
from gama_core.agent import run_agent_bounded as rab

POSIX = os.name == "posix" and hasattr(os, "killpg")


class DummyProc:
    def __init__(self, pid=999999):
        self.pid = pid
        self.returncode = None

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        self.returncode = 0
        return 0


class FakeHarness:
    def __init__(self):
        self.events = []
        self.logs = []
        self.reg = []
        self.unreg = []
        self.stop_sids = set()
        self.deadlines = set()
        self.harbor = False
        self.active_updates = []

    def emit_event(self, d):
        self.events.append(d)

    def log(self, *a, **k):
        self.logs.append((a, k))

    def _harbor_bridge_active(self, sid=""):
        return bool(self.harbor)

    def _pgid_register(self, pid, sid=""):
        self.reg.append((int(pid), sid))

    def _pgid_unregister(self, pid, sid=""):
        self.unreg.append((int(pid), sid))

    def _stop_flagged(self, sid=""):
        return sid in self.stop_sids

    def _deadline_mark(self, sid=""):
        self.deadlines.add(sid)

    def _stop_flag_set(self, sid=""):
        self.stop_sids.add(sid)

    def _subagent_active_update(self, sid, **kw):
        self.active_updates.append((sid, kw))


def _spec(sub_sid, **kw):
    d = {"v": 1, "kind": "subagent_worker", "sub_sid": sub_sid,
         "parent_sid": "p1", "cwd": os.getcwd()}
    d.update(kw)
    return d


# 1) availability / spec building -----------------------------------------

def test_worker_available_matrix(monkeypatch):
    ok, _ = sp.worker_available(None, "sub-1", env={}, posix=False)
    assert ok is False
    ok, _ = sp.worker_available(None, "sub-1", env={}, posix=True)
    assert ok is True
    for val in ("0", "off", "false", "thread", "threads"):
        ok, _ = sp.worker_available(None, "sub-1", env={"GAMA_SUBAGENT_ISOLATION": val}, posix=True)
        assert ok is False, val
    ok, _ = sp.worker_available(None, "sub-1", env={"GAMA_SUBAGENT_WORKER": "1"}, posix=True)
    assert ok is False
    h = FakeHarness()
    h.harbor = True
    ok, why = sp.worker_available(h, "sub-1", env={}, posix=True)
    assert ok is False and "harbor" in why
    monkeypatch.setattr(sp.sys, "frozen", True, raising=False)
    ok, _ = sp.worker_available(None, "sub-1", env={}, posix=True)
    assert ok is False


def test_build_spec_captures_state_and_is_json_safe():
    cv_sid = contextvars.ContextVar("sid", default="parent-1")
    cv_tok = contextvars.ContextVar("tok", default="SECRET-TOKEN-123")
    cv_user = contextvars.ContextVar("user", default="do thing")
    cv_plan = contextvars.ContextVar("plan", default="plan")
    cv_plan.set("plan")
    h = types.SimpleNamespace(
        _CUR_SID_V=cv_sid, _CUR_TOKEN_V=cv_tok, _CUR_USER_V=cv_user,
        _profile=lambda: "external", _model_override_get=lambda: "m-override",
        _PLAN_MODE_V=cv_plan,
        _TOOLSPEC_TLS=types.SimpleNamespace(raw="fs_read,run"),
        _WT_TLS=types.SimpleNamespace(dir="/tmp/wt"),
        _SUB_DEPTH=types.SimpleNamespace(d=1),
        _BUDGET_TLS=types.SimpleNamespace(max_usd=1.5, max_tokens=1000),
        _llm_ctx_get=lambda k: {"request_id": "req-1", "sid": "sub-x", "source": "subagent"}.get(k),
        _superadmin=lambda s: True,
        _grant_info=lambda sid: (True, "full", 100.0),
    )
    spec = sp.build_worker_spec(h, "do " * 50000, "sub-x", 7, "m1", timeout=12)
    assert spec["sub_sid"] == "sub-x" and spec["parent_sid"] == "parent-1"
    assert spec["parent_tok"] == "SECRET-TOKEN-123"
    assert spec["has_toolspec"] is True and spec["toolspec_raw"] == "fs_read,run"
    assert spec["wt_dir"] == "/tmp/wt" and spec["sub_depth"] == 1
    assert spec["model_override"] == "m-override" and spec["plan_mode"] == "plan"
    assert spec["budget_usd"] == 1.5 and spec["budget_tokens"] == 1000
    assert spec["max_steps"] == 7 and spec["timeout_s"] == 12.0
    assert spec["eff_full"] is False  # parent superadmin grant != subagent superadmin grant
    assert len(spec["task"]) <= 64000
    import json
    assert json.dumps(spec)  # JSON-safe
    assert sp.run_subagent_worker(types.SimpleNamespace(), "t", "sub-x", 1, None) is None


def test_spawn_spec_is_stdin_not_argv_or_env(monkeypatch, tmp_path):
    seen = {}
    wd = tmp_path / "wdir"
    wd.mkdir()

    def fake_mkdtemp(prefix=None):
        return str(wd)

    def fake_popen(argv, **kw):
        seen["argv"] = argv
        seen["env"] = kw.get("env") or {}
        seen["kw"] = kw
        raise RuntimeError("stop-before-spawn")

    monkeypatch.setattr(sp.tempfile, "mkdtemp", fake_mkdtemp)
    monkeypatch.setattr(sp.subprocess, "Popen", fake_popen)
    spec = _spec("sub-spawntest", parent_tok="TOP-SECRET-VALUE-XYZ", stub="echo")
    with pytest.raises(RuntimeError):
        sp.spawn_worker(FakeHarness(), spec)
    assert seen["argv"] == [sp.sys.executable, "-m", "gama_core.agent.subagent_worker"]
    assert "TOP-SECRET-VALUE-XYZ" not in " ".join(seen["argv"])
    assert all("TOP-SECRET-VALUE-XYZ" not in str(v) for v in seen["env"].values())
    assert seen["env"]["GAMA_SUBAGENT_WORKER"] == "1"
    assert seen["env"]["GAMA_SUBAGENT_ISOLATION"] == "thread"
    assert seen["env"]["PYTHONSAFEPATH"] == "1"
    assert seen["kw"]["start_new_session"] is True
    assert seen["kw"]["cwd"] == str(wd)  # trusted empty worker dir, not project cwd
    assert seen["env"]["PYTHONPATH"] == str(pathlib.Path(sp.__file__).resolve().parents[2])


# 2) process worker: result, lifecycle, timeout, cancel, events -----------

@pytest.mark.skipif(not POSIX, reason="POSIX process groups only")
def test_echo_worker_result_events_and_registry():
    h = FakeHarness()
    wp = sp.spawn_worker(h, _spec("sub-echo1", stub="echo", stub_text="hi"))
    out = sp.wait_worker(h, wp, 5)
    assert out["ok"] is True and out["say"] == "stub-echo"
    assert out["worker"] is True and out["worker_pid"] == wp.pgid
    assert any(e.get("text") == "hi" and e.get("sid") == "sub-echo1" for e in h.events)
    assert h.reg == [(wp.pgid, "sub-echo1")]
    assert h.unreg == [(wp.pgid, "sub-echo1")]
    assert "sub-echo1" not in sp._WORKERS
    assert not os.path.isdir(wp.worker_dir)


@pytest.mark.skipif(not POSIX, reason="POSIX process groups only")
def test_timeout_kills_worker_and_returns_partial_progress():
    h = FakeHarness()
    wp = sp.spawn_worker(h, _spec("sub-timeout1", stub="progress"))
    t0 = time.time()
    out = sp.wait_worker(h, wp, 0.4)
    elapsed = time.time() - t0
    assert out["ok"] is False and out["timeout"] is True
    assert out["status"] == "harness_timeout" and out["engine"] == "timeout"
    assert out["worker"] is True and out["killed_pgid"] == wp.pgid
    assert out["partial"] is True and out["steps"] == 3 and out["tool_calls"] == 2
    assert out["phase"] == "tools" and out["last_tool"] == "fs_read"
    assert out["kill_signals"] and "SIGTERM" in out["kill_signals"]
    assert elapsed < 3.0
    assert wp.proc.poll() is not None
    assert "sub-timeout1" not in sp._WORKERS
    assert "sub-timeout1" in h.deadlines


@pytest.mark.skipif(not POSIX, reason="POSIX process groups only")
def test_timeout_kills_descendant_group(tmp_path):
    h = FakeHarness()
    pid_file = tmp_path / "child.pid"
    wp = sp.spawn_worker(h, _spec("sub-desc1", stub="spawn_child",
                                  stub_child_pid_file=str(pid_file)))
    end = time.time() + 3
    while not pid_file.exists() and time.time() < end:
        time.sleep(0.05)
    assert pid_file.exists()
    child_pid = int(pid_file.read_text().strip())
    out = sp.wait_worker(h, wp, 0.4)
    assert out["timeout"] is True and out["worker"] is True
    assert wp.proc.poll() is not None
    end = time.time() + 2
    alive = True
    while time.time() < end:
        try:
            os.kill(child_pid, 0)
            time.sleep(0.05)
        except ProcessLookupError:
            alive = False
            break
    assert alive is False


@pytest.mark.skipif(not POSIX, reason="POSIX process groups only")
def test_timeout_kills_detached_setsid_child(tmp_path):
    h = FakeHarness()
    pid_file = tmp_path / "detached.pid"
    wp = sp.spawn_worker(h, _spec("sub-detach1", stub="detach_child",
                                  stub_child_pid_file=str(pid_file)))
    end = time.time() + 3
    while not pid_file.exists() and time.time() < end:
        time.sleep(0.05)
    assert pid_file.exists()
    child_pid = int(pid_file.read_text().strip())
    out = sp.wait_worker(h, wp, 0.5)
    assert out["timeout"] is True
    end = time.time() + 2
    alive = True
    while time.time() < end:
        try:
            os.kill(child_pid, 0)
            time.sleep(0.05)
        except ProcessLookupError:
            alive = False
            break
    assert alive is False


@pytest.mark.skipif(not POSIX, reason="POSIX process groups only")
def test_normal_exit_kills_setsid_descendant(tmp_path):
    h = FakeHarness()
    pid_file = tmp_path / "detached_exit.pid"
    wp = sp.spawn_worker(h, _spec("sub-detach-exit", stub="spawn_detached_exit",
                                  stub_child_pid_file=str(pid_file)))
    out = sp.wait_worker(h, wp, 5)
    assert out["ok"] is True and out["say"] == "detached-exit"
    child_pid = int(pid_file.read_text().strip())
    end = time.time() + 2
    alive = True
    while time.time() < end:
        try:
            os.kill(child_pid, 0)
            time.sleep(0.05)
        except ProcessLookupError:
            alive = False
            break
    assert alive is False


@pytest.mark.skipif(not POSIX, reason="POSIX process groups only")
def test_cancel_via_stop_flag_kills_worker():
    h = FakeHarness()
    wp = sp.spawn_worker(h, _spec("sub-cancel-flag", stub="sleep", stub_sleep=30))
    timer = threading.Timer(0.15, lambda: h.stop_sids.add("sub-cancel-flag"))
    timer.start()
    t0 = time.time()
    out = sp.wait_worker(h, wp, 5)
    timer.cancel()
    assert out["ok"] is False and out["stopped"] is True and out["cancelled"] is True
    assert out["status"] == "cancelled" and out["worker"] is True
    assert out["killed_pgid"] == wp.pgid and out["kill_signals"]
    assert time.time() - t0 < 3.0
    assert wp.proc.poll() is not None


@pytest.mark.skipif(not POSIX, reason="POSIX process groups only")
def test_cancel_via_cancel_token_kills_worker():
    h = FakeHarness()
    sid = "sub-cancel-token-191"
    cancel_token.reset_sid(sid)
    wp = sp.spawn_worker(h, _spec(sid, stub="sleep", stub_sleep=30))
    timer = threading.Timer(0.15, lambda: cancel_token.cancel_sid(sid, "test cancel"))
    timer.start()
    try:
        out = sp.wait_worker(h, wp, 5)
    finally:
        timer.cancel()
        cancel_token.clear_sid(sid)
    assert out["cancelled"] is True and out["status"] == "cancelled"
    assert wp.proc.poll() is not None


@pytest.mark.skipif(not POSIX, reason="POSIX process groups only")
def test_events_stream_junk_dropped_and_sid_normalized():
    h = FakeHarness()
    wp = sp.spawn_worker(h, _spec("sub-events1", stub="events"))
    out = sp.wait_worker(h, wp, 5)
    assert out["ok"] is True
    assert len(h.events) == 7
    assert all(e.get("sid") == "sub-events1" for e in h.events)
    assert [e.get("text") for e in h.events[:2]] == ["ev0", "spoof0"]
    assert h.events[-1].get("text") == "parentspoof" and h.events[-1].get("sid") == "sub-events1"
    assert out["worker_events_dropped"] >= 2
    ev = sp.sanitize_event({"type": "x", "tok": "secret", "text": "ok"})
    assert ev == {"type": "x", "text": "ok"}


@pytest.mark.skipif(not POSIX, reason="POSIX process groups only")
def test_missing_and_corrupt_result_are_failures():
    h = FakeHarness()
    wp = sp.spawn_worker(h, _spec("sub-noresult1", stub="no_result"))
    out = sp.wait_worker(h, wp, 5)
    assert out["ok"] is False and out["worker"] is True
    assert "worker_no_result" in out["err"]
    wp2 = sp.spawn_worker(h, _spec("sub-corrupt1", stub="corrupt_result"))
    out2 = sp.wait_worker(h, wp2, 5)
    assert out2["ok"] is False and "worker_no_result" in out2["err"]


@pytest.mark.skipif(not POSIX, reason="POSIX process groups only")
def test_import_harness_stub_and_worker_keep_env():
    h = FakeHarness()
    wp = sp.spawn_worker(h, _spec("sub-import1", stub="import_harness"))
    out = sp.wait_worker(h, wp, 30)
    assert out["ok"] is True and out["say"] == "imported"
    assert any(e.get("type") == "worker_harness_ready" for e in h.events)


# 3) child neutralization + integration hooks -----------------------------

def test_child_neutralize_makes_parent_writers_noop():
    class H:
        def __init__(self):
            self.n = 0
        def _sess_persist(self):
            self.n += 1
            return "written"
        def _subagent_hist_add(self, rec):
            self.n += 1
            return "written"

    H._turn_log_write = lambda *a, **k: "written"
    H._bg_subs_save = lambda: "written"
    sw._neutralize(H)
    assert H._sess_persist() is None
    assert H._subagent_hist_add({"x": 1}) is None
    assert H._turn_log_write() is None
    assert H._bg_subs_save() is None


class BoundedH:
    def __init__(self, inner=None):
        self._AGENT_SEM = threading.Semaphore(1)
        self._SUBAGENT_SEM = threading.Semaphore(1)
        self._final_evidence_guard = lambda o: o
        self._otel_begin = lambda n, a: ("c", "s")
        self._otel_end = lambda *a: None
        self._turn_log_write = lambda *a, **k: None
        self._run_agent_bounded_inner = inner or (lambda *a, **k: {"ok": True, "inner": True})
        self.os = os
        self.time = time


def test_run_agent_bounded_uses_worker_only_for_sub_sid(monkeypatch):
    calls = []
    monkeypatch.setattr(sp, "run_subagent_worker",
                        lambda h, text, sid, max_steps, model, timeout=None: (
                            calls.append((sid, timeout)) or {"ok": True, "worker": True, "steps": 2}))
    inner = []
    h = BoundedH(lambda *a, **k: inner.append(a) or {"ok": True, "inner": True})
    out = rab._run_agent_bounded(h, "t", "sub-hook1", 3, "m", timeout=7)
    assert out["worker"] is True and calls == [("sub-hook1", 7)] and not inner
    out2 = rab._run_agent_bounded(h, "t", "parent-sid", 3, "m", timeout=7)
    assert out2["inner"] is True and len(inner) == 1 and len(calls) == 1


def test_run_agent_bounded_falls_back_when_worker_none_or_raises(monkeypatch):
    inner = []
    h = BoundedH(lambda *a, **k: inner.append(a) or {"ok": True, "inner": True})
    monkeypatch.setattr(sp, "run_subagent_worker", lambda *a, **k: None)
    assert rab._run_agent_bounded(h, "t", "sub-fb1", 3, "m", timeout=7)["inner"] is True
    monkeypatch.setattr(sp, "run_subagent_worker",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("spawn fail")))
    assert rab._run_agent_bounded(h, "t", "sub-fb2", 3, "m", timeout=7)["inner"] is True
    assert len(inner) == 2


def test_run_agent_bounded_does_not_retry_worker_failure(monkeypatch):
    inner = []
    h = BoundedH(lambda *a, **k: inner.append(a) or {"ok": True, "inner": True})
    monkeypatch.setattr(sp, "run_subagent_worker",
                        lambda *a, **k: {"ok": False, "worker": True, "err": "worker_no_result rc=0"})
    out = rab._run_agent_bounded(h, "t", "sub-fail1", 3, "m", timeout=7)
    assert out["ok"] is False and out["worker"] is True and not inner


@pytest.mark.skipif(not POSIX, reason="POSIX process groups only")
def test_run_subagent_worker_disabled_and_stub_success(monkeypatch):
    h = FakeHarness()
    monkeypatch.setenv("GAMA_SUBAGENT_ISOLATION", "thread")
    assert sp.run_subagent_worker(h, "t", "sub-run1", 2, "m", 5) is None
    monkeypatch.delenv("GAMA_SUBAGENT_ISOLATION", raising=False)
    monkeypatch.setattr(sp, "build_worker_spec", lambda *a, **k: _spec("sub-run1", stub="echo",
                                                                       stub_text="via-run"))
    out = sp.run_subagent_worker(h, "t", "sub-run1", 2, "m", 5)
    assert out["ok"] is True and out["worker"] is True and out["say"] == "stub-echo"
    assert any(e.get("text") == "via-run" for e in h.events)
    monkeypatch.setattr(sp, "build_worker_spec", lambda *a, **k: _spec(
        "sub-run2", permission_mode="acceptEdits", stub="echo"))
    assert sp.run_subagent_worker(h, "t", "sub-run2", 2, "m", 5) is None  # approval modes use threads


def test_tool_subagent_prefers_worker_usage_and_cancelled_flag(monkeypatch):
    import importlib.util
    import sys
    p = pathlib.Path(__file__).with_name("test_tool_subagent_module.py")
    spec = importlib.util.spec_from_file_location("_b191_tsub_mod", str(p))
    tm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tm)

    class PM:
        def set_mode(self, sid, mode):
            pass

        def current_mode(self, sid):
            return "mode"

        def clear_mode(self, sid):
            pass

        def child_profile_for_sid(self, sid, kind=None):
            return None

    class PP:
        @staticmethod
        def set_active_profile(p):
            return "tok"

        @staticmethod
        def reset_active_profile(t):
            pass

    monkeypatch.setitem(sys.modules, "gama_permission_modes", PM())
    monkeypatch.setitem(sys.modules, "gama_permission_profiles", PP)
    usage = {"llm_calls": 1, "prompt_tokens": 5, "completion_tokens": 3,
             "cache_hit_tokens": 0, "cost_usd": 0.001, "models": {"m": 1}}
    h = tm.make_harness(_run_agent_bounded=lambda *a, **k: {
        "ok": True, "say": "worker done", "steps": 2, "usage": usage,
        "worker": True, "worker_pid": 123, "killed_pgid": 123,
        "kill_signals": ["SIGTERM"]})
    r = tm.call(h, "task")
    assert r["ok"] is True and r["worker"] is True and r["worker_pid"] == 123
    assert r["killed_pgid"] == 123 and r["kill_signals"] == ["SIGTERM"]
    assert r["usage"]["llm_calls"] == 1
    assert h.rec.spend and h.rec.spend[-1]["llm_calls"] == 1
    h2 = tm.make_harness(_run_agent_bounded=lambda *a, **k: {
        "ok": False, "cancelled": True, "stopped": True, "say": "cancel"})
    r2 = tm.call(h2, "task")
    assert r2["cancelled"] is True and r2["status"] == "cancelled"


def test_worker_files_do_not_import_harness_at_module_top():
    root = pathlib.Path(__file__).resolve().parents[2]
    proc_src = (root / "gama_core/agent/subagent_proc.py").read_text(encoding="utf-8")
    worker_src = (root / "gama_core/agent/subagent_worker.py").read_text(encoding="utf-8")
    assert "import gama_harness" not in proc_src.split("def ", 1)[0]
    head = worker_src.split("def ", 1)[0]
    assert "import gama_harness" not in head
    assert len((root / "gama_harness.py").read_text(encoding="utf-8").splitlines()) == 5065
