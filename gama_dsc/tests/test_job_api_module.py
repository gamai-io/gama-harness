"""Offline characterization tests for gama_job_api and the harness wrappers."""
import contextvars
import json
import os
import sys
import threading
import time
import types

import pytest

import gama_job_api as ja
import gama_harness as g


class _Pool:
    def __init__(self, fail=None):
        self.calls = []
        self.fail = fail

    def submit(self, *a, **k):
        if self.fail:
            raise self.fail
        self.calls.append((a, k))


def _ns(tmp_path, **over):
    h = types.SimpleNamespace()
    h.JOBS_FILE = str(tmp_path / "jobs.json")
    h._JOBS = {}
    h._JOBS_LOADED = [False]
    h.JOBS_LOCK = threading.RLock()
    h._JOB_MAX = 50
    h._JOB_TTL = 1800
    h._JOB_KEEP_LIST = 30
    h._JOB_POOL = [None]
    h._CUR_SID_V = contextvars.ContextVar("sid_%d" % id(h), default="")
    h._TOOLSPEC_TLS = threading.local()
    h.logs = []
    h.log = lambda msg, lvl="info": h.logs.append((lvl, msg))
    h.os = os
    h.json = json
    h.threading = threading
    h.time = time
    h._truncate = lambda s, n=100: str(s)[:n]
    h._profile_norm = lambda p: (str(p).strip().lower() if p else "")
    h._profile_default = lambda: "dflt"
    h.profile_set = []
    h._set_profile = lambda p: h.profile_set.append(p)
    h.run_calls = []
    h.run_result = {"ok": True, "say": "hi", "engine": "agent", "steps": 3, "verified": True}

    def _rab(text, sid, steps, model, timeout=None):
        h.run_calls.append((text, sid, steps, model, timeout))
        if isinstance(h.run_result, Exception):
            raise h.run_result
        return h.run_result
    h._run_agent_bounded = _rab
    h.stopped = set()
    h.stop_requested = lambda sid: sid in h.stopped
    h._stop_file = lambda sid: str(tmp_path / ("stop_%s" % sid))
    h.tel = []
    h._tel_log_chat = lambda *a: h.tel.append(a)
    h._job_pool = lambda: ja.job_pool(h)
    h._job_save = lambda: ja.job_save(h)
    h._job_ensure_loaded = lambda: ja.job_ensure_loaded(h)
    h._job_purge = lambda: ja.job_purge(h)
    h._job_preview = lambda t, n=120: ja.job_preview(h, t, n)
    h._job_worker = lambda *a, **k: None
    for k, v in over.items():
        setattr(h, k, v)
    return h


@pytest.fixture
def h(tmp_path):
    return _ns(tmp_path)


@pytest.fixture
def fake_modes(monkeypatch):
    m = types.ModuleType("gama_permission_modes")
    m.seen = []

    def cp(sid, kind=None):
        m.seen.append((sid, kind))
        return {"mode": "x", "sid": sid}
    m.child_profile_for_sid = cp
    monkeypatch.setitem(sys.modules, "gama_permission_modes", m)
    return m


# ---------- pool ----------
def test_pool_lazy_singleton_and_min_workers(h, monkeypatch):
    monkeypatch.setenv("GAMA_JOB_POOL", "1")
    p = ja.job_pool(h)
    try:
        assert p is ja.job_pool(h)
        assert h._JOB_POOL[0] is p
        assert p._max_workers == 4
    finally:
        p.shutdown(wait=False)


def test_pool_env_workers_and_reuse_existing(h, monkeypatch):
    monkeypatch.setenv("GAMA_JOB_POOL", "9")
    p = ja.job_pool(h)
    try:
        assert p._max_workers == 9
    finally:
        p.shutdown(wait=False)
    sentinel = object()
    h._JOB_POOL[0] = sentinel
    assert ja.job_pool(h) is sentinel


def test_pool_empty_env_defaults_16(h, monkeypatch):
    monkeypatch.setenv("GAMA_JOB_POOL", "")
    p = ja.job_pool(h)
    try:
        assert p._max_workers == 16
    finally:
        p.shutdown(wait=False)


# ---------- save ----------
def test_save_writes_json_mode_600(h):
    h._JOBS["a"] = {"id": "a", "text": "čšž"}
    ja.job_save(h)
    assert json.load(open(h.JOBS_FILE, encoding="utf-8")) == h._JOBS
    assert (os.stat(h.JOBS_FILE).st_mode & 0o777) == 0o600
    assert [f for f in os.listdir(os.path.dirname(h.JOBS_FILE)) if ".tmp." in f] == []


def test_save_error_logged_not_raised(h, tmp_path):
    h.JOBS_FILE = str(tmp_path / "nodir" / "jobs.json")
    ja.job_save(h)
    assert h.logs and h.logs[-1][0] == "warn" and "JOB_SAVE_V1" in h.logs[-1][1]


def test_save_unserializable_logged(h):
    h._JOBS["a"] = {"x": object()}
    ja.job_save(h)
    assert any("JOB_SAVE_V1" in m for _, m in h.logs)
    assert not os.path.exists(h.JOBS_FILE)


# ---------- ensure_loaded ----------
def test_ensure_loaded_missing_file_does_not_mark_loaded(h):
    ja.job_ensure_loaded(h)
    assert h._JOBS == {} and h._JOBS_LOADED[0] is False


def test_ensure_loaded_loads_dicts_only_and_marks(h):
    json.dump({"a": {"id": "a"}, "b": "bad", 3: {"id": "3"}}, open(h.JOBS_FILE, "w"))
    ja.job_ensure_loaded(h)
    assert h._JOBS == {"a": {"id": "a"}, "3": {"id": "3"}}
    assert h._JOBS_LOADED[0] is True
    assert any("ucitano 2" in m for _, m in h.logs)


def test_ensure_loaded_idempotent(h):
    h._JOBS_LOADED[0] = True
    json.dump({"a": {"id": "a"}}, open(h.JOBS_FILE, "w"))
    ja.job_ensure_loaded(h)
    assert h._JOBS == {}


def test_ensure_loaded_non_dict_root_ignored(h):
    json.dump([1, 2], open(h.JOBS_FILE, "w"))
    ja.job_ensure_loaded(h)
    assert h._JOBS == {} and h._JOBS_LOADED[0] is True


def test_ensure_loaded_corrupt_renamed(h, tmp_path):
    open(h.JOBS_FILE, "w").write("{not json")
    ja.job_ensure_loaded(h)
    assert h._JOBS_LOADED[0] is True
    assert not os.path.exists(h.JOBS_FILE)
    assert any(".corrupt." in f for f in os.listdir(tmp_path))
    assert h.logs[-1][0] == "warn"


# ---------- purge ----------
def test_purge_ttl_keeps_active_and_fresh(h):
    now = time.time()
    h._JOBS.update({
        "old_done": {"status": "done", "ts": now - 5000},
        "old_run": {"status": "running", "ts": now - 5000},
        "old_q": {"status": "queued", "ts": now - 5000},
        "fresh": {"status": "done", "ts": now},
        "old_fail": {"status": "failed", "ts": now - 5000},
    })
    assert ja.job_purge(h) == 2
    assert set(h._JOBS) == {"old_run", "old_q", "fresh"}


def test_purge_max_drops_oldest(h):
    h._JOB_MAX = 3
    now = time.time()
    for i in range(6):
        h._JOBS["j%d" % i] = {"status": "running", "ts": now - (100 - i)}
    assert ja.job_purge(h) == 3
    assert set(h._JOBS) == {"j3", "j4", "j5"}


def test_purge_nothing(h):
    h._JOBS["a"] = {"status": "done", "ts": time.time()}
    assert ja.job_purge(h) == 0


def test_purge_missing_ts_counts_as_ancient(h):
    h._JOBS["a"] = {"status": "done"}
    assert ja.job_purge(h) == 1


# ---------- preview ----------
def test_preview_collapses_ws_and_truncates():
    assert ja.job_preview(None, "a \n\t b   c") == "a b c"
    assert ja.job_preview(None, "x" * 500) == "x" * 120
    assert ja.job_preview(None, "abcdef", n=3) == "abc"
    assert ja.job_preview(None, None) == ""


def test_preview_bad_str_returns_empty():
    class Bad:
        def __bool__(self):
            return True

        def __str__(self):
            raise ValueError
    assert ja.job_preview(None, Bad()) == ""


# ---------- create ----------
def test_create_defaults_and_record(h, fake_modes):
    h._CUR_SID_V.set("parent")
    h._job_pool = lambda: _Pool()
    r = ja.job_create(h, "  hello ", None)
    assert r["ok"] is True and r["status"] == "queued" and len(r["id"]) == 8
    j = h._JOBS[r["id"]]
    assert j["status"] == "queued" and j["sid"] == "job"
    assert j["text"] == "hello"[:0] + "hello"
    assert j["model"] == "" and j["profile"] == "dflt" and j["max_steps"] == 40
    assert j["cancel"] is False and j["tools"] is None
    assert j["perm_profile"] == {"mode": "x", "sid": "parent"}
    assert fake_modes.seen == [("parent", "subagent")]
    assert j["ts"] == j["created"]
    assert json.load(open(h.JOBS_FILE))[r["id"]]["id"] == r["id"]
    assert any("JOB_API_V1: create" in m and "tools=-" in m for _, m in h.logs)


def test_create_text_whitespace_collapsed_and_4000_cap(h, fake_modes):
    h._job_pool = lambda: _Pool()
    r = ja.job_create(h, "a\n\nb " + "z" * 5000, "s")
    t = h._JOBS[r["id"]]["text"]
    assert t.startswith("a b zzz") and len(t) == 4000


def test_create_fields_profile_tools_model_steps(h, fake_modes):
    pool = _Pool()
    h._job_pool = lambda: pool
    r = ja.job_create(h, "t", "sid1", max_steps=0, model="m1", profile=" Dev ", tools=["a", "b"])
    j = h._JOBS[r["id"]]
    assert j["max_steps"] == 40 and j["model"] == "m1" and j["profile"] == "dev"
    assert j["tools"] == ["a", "b"]
    assert any("tools=['a', 'b']" in m for _, m in h.logs)
    (args, kw), = pool.calls
    assert args[0] is h._job_worker
    assert args[1:] == (r["id"], "t", "sid1", 0, "m1", "dev", ["a", "b"], j["perm_profile"])
    assert kw == {}


def test_create_perm_profile_failure_none(h, monkeypatch):
    m = types.ModuleType("gama_permission_modes")

    def boom(*a, **k):
        raise RuntimeError("x")
    m.child_profile_for_sid = boom
    monkeypatch.setitem(sys.modules, "gama_permission_modes", m)
    h._job_pool = lambda: _Pool()
    r = ja.job_create(h, "t", "s")
    assert h._JOBS[r["id"]]["perm_profile"] is None


def test_create_pool_failure_marks_failed(h, fake_modes):
    h._job_pool = lambda: _Pool(fail=RuntimeError("pool down"))
    r = ja.job_create(h, "t", "s")
    assert r["ok"] is False and r["err"] == "pool: pool down" and r["id"] in h._JOBS
    j = h._JOBS[r["id"]]
    assert j["status"] == "failed" and j["error"] == "pool: pool down" and "finished" in j
    assert json.load(open(h.JOBS_FILE))[r["id"]]["status"] == "failed"


def test_create_purges_and_ensures_loaded(h, fake_modes):
    h._job_pool = lambda: _Pool()
    h._JOBS["old"] = {"status": "done", "ts": 1}
    ja.job_create(h, "t", "s")
    assert "old" not in h._JOBS


def test_create_runs_worker_in_thread_when_pool_threaded(h, fake_modes):
    """Pool submit target is the harness _job_worker; run it to completion."""
    done = threading.Event()
    seen = []

    class TP:
        def submit(self, fn, *a):
            def run():
                seen.append((fn, a))
                done.set()
            threading.Thread(target=run).start()
    h._job_pool = lambda: TP()
    r = ja.job_create(h, "t", "s")
    assert done.wait(2) and seen[0][1][0] == r["id"]


# ---------- worker ----------
def _mk(h, jid="j1", **kw):
    d = {"id": jid, "status": "queued", "sid": "s", "text": "t", "ts": time.time(), "cancel": False}
    d.update(kw)
    h._JOBS[jid] = d
    return d


def test_worker_success(h, monkeypatch):
    monkeypatch.setenv("GAMA_JOB_TIMEOUT", "77")
    j = _mk(h)
    ja.job_worker(h, "j1", "task", "s", 5, "mod", profile="p", tools=["x"])
    assert h.profile_set == ["p"] and h._TOOLSPEC_TLS.raw == ["x"]
    assert h.run_calls == [("task", "s", 5, "mod", 77)]
    assert j["status"] == "done" and "started" in j and "finished" in j
    r = j["result"]
    assert r["ok"] is True and r["say"] == "hi" and r["engine"] == "agent"
    assert r["steps"] == 3 and r["verified"] is True and r["error"] == ""
    assert isinstance(j["ms"], int)
    assert json.load(open(h.JOBS_FILE))["j1"]["status"] == "done"
    assert h.tel[0][:3] == ("j1", "s", "job") and h.tel[0][4] is h.run_result


def test_worker_default_steps_and_timeout(h, monkeypatch):
    monkeypatch.delenv("GAMA_JOB_TIMEOUT", raising=False)
    _mk(h)
    ja.job_worker(h, "j1", "t", "s", None, None)
    assert h.run_calls[0][2] == 40 and h.run_calls[0][4] == 3600
    assert h._TOOLSPEC_TLS.raw is None


def test_worker_engine_fallback_fastpath_and_truncation(h):
    h.run_result = {"ok": True, "say": "y" * 9000, "fastpath": "fp"}
    j = _mk(h)
    ja.job_worker(h, "j1", "t", "s", 1, None)
    assert j["result"]["engine"] == "fp" and len(j["result"]["say"]) == 8000


def test_worker_not_ok_failed_with_error_from_say(h):
    h.run_result = {"ok": False, "say": "nope" * 100}
    j = _mk(h)
    ja.job_worker(h, "j1", "t", "s", 1, None)
    assert j["status"] == "failed"
    assert j["result"]["error"] == ("nope" * 100)[:200]
    assert j["result"]["engine"] == "agent"


def test_worker_none_result_treated_as_empty(h):
    h.run_result = None
    j = _mk(h)
    ja.job_worker(h, "j1", "t", "s", 1, None)
    assert j["status"] == "failed" and j["result"]["steps"] == 0


def test_worker_exception(h):
    h.run_result = RuntimeError("kaboom")
    j = _mk(h)
    ja.job_worker(h, "j1", "t", "s", 1, None)
    assert j["status"] == "failed"
    assert j["result"]["error"] == "kaboom" and j["result"]["say"] == "Error: kaboom"
    assert j["result"]["engine"] == "error"
    assert len(h.tel) == 1


def test_worker_unknown_job_returns_without_running(h):
    ja.job_worker(h, "nope", "t", "s", 1, None)
    assert h.run_calls == [] and h.tel == []


def test_worker_pre_cancelled_skips_run(h):
    j = _mk(h, cancel=True, status="cancelled")
    ja.job_worker(h, "j1", "t", "s", 1, None)
    assert h.run_calls == [] and j["status"] == "cancelled" and j["ms"] == 0
    assert "finished" in j and "result" not in j


def test_worker_cancel_during_run(h):
    j = _mk(h)
    orig = h._run_agent_bounded

    def rab(*a, **k):
        j["cancel"] = True
        return orig(*a, **k)
    h._run_agent_bounded = rab
    ja.job_worker(h, "j1", "t", "s", 1, None)
    assert j["status"] == "cancelled" and j["result"]["ok"] is True


def test_worker_stop_requested_marks_cancelled(h):
    h.stopped.add("s")
    j = _mk(h)
    ja.job_worker(h, "j1", "t", "s", 1, None)
    assert j["status"] == "cancelled"


def test_worker_stop_requested_raises_ignored(h):
    def bad(sid):
        raise RuntimeError
    h.stop_requested = bad
    j = _mk(h)
    ja.job_worker(h, "j1", "t", "s", 1, None)
    assert j["status"] == "done"


def test_worker_job_removed_while_running_no_result(h):
    j = _mk(h)
    orig = h._run_agent_bounded

    def rab(*a, **k):
        h._JOBS.clear()
        return orig(*a, **k)
    h._run_agent_bounded = rab
    ja.job_worker(h, "j1", "t", "s", 1, None)
    assert h.tel == []


def test_worker_set_profile_failure_ignored(h):
    def bad(p):
        raise RuntimeError
    h._set_profile = bad
    j = _mk(h)
    ja.job_worker(h, "j1", "t", "s", 1, None, profile="p")
    assert j["status"] == "done"


def test_worker_telemetry_failure_ignored(h):
    def bad(*a):
        raise RuntimeError
    h._tel_log_chat = bad
    j = _mk(h)
    ja.job_worker(h, "j1", "t", "s", 1, None)
    assert j["status"] == "done"


def test_worker_permission_profile_set_and_reset(h, monkeypatch):
    m = types.ModuleType("gama_permission_profiles")
    m.events = []
    m.set_active_profile = lambda p: (m.events.append(("set", p)), "tok")[1]
    m.reset_active_profile = lambda t: m.events.append(("reset", t))
    monkeypatch.setitem(sys.modules, "gama_permission_profiles", m)
    _mk(h)
    ja.job_worker(h, "j1", "t", "s", 1, None, perm_profile={"a": 1})
    assert m.events == [("set", {"a": 1}), ("reset", "tok")]


def test_worker_permission_profile_reset_on_error_and_skipped_non_dict(h, monkeypatch):
    m = types.ModuleType("gama_permission_profiles")
    m.events = []
    m.set_active_profile = lambda p: (m.events.append(("set", p)), "tok")[1]
    m.reset_active_profile = lambda t: m.events.append(("reset", t))
    monkeypatch.setitem(sys.modules, "gama_permission_profiles", m)
    _mk(h)
    h.run_result = RuntimeError("e")
    ja.job_worker(h, "j1", "t", "s", 1, None, perm_profile={"a": 1})
    assert m.events[-1] == ("reset", "tok")
    m.events.clear()
    _mk(h, "j2")
    h.run_result = {"ok": True}
    ja.job_worker(h, "j2", "t", "s", 1, None, perm_profile=None)
    assert m.events == []


def test_worker_save_failure_does_not_crash(h, tmp_path):
    h.JOBS_FILE = str(tmp_path / "nodir" / "j.json")
    j = _mk(h)
    ja.job_worker(h, "j1", "t", "s", 1, None)
    assert j["status"] == "done"


# ---------- get ----------
def test_get_unknown_and_none(h):
    assert ja.job_get(h, "zzz") is None
    assert ja.job_get(h, None) is None


def test_get_shape_with_result_and_error(h):
    _mk(h, text="a  b", status="done", ms=5, result={"ok": True}, error="E")
    r = ja.job_get(h, "j1")
    assert r == {"ok": True, "id": "j1", "status": "done", "sid": "s", "ms": 5,
                 "preview": "a b", "result": {"ok": True}, "error": "E"}


def test_get_minimal_omits_result_error(h):
    _mk(h)
    r = ja.job_get(h, "j1")
    assert "result" not in r and "error" not in r and r["ms"] is None


def test_get_purges_and_saves(h):
    _mk(h, "old", status="done", ts=1)
    _mk(h, "new")
    assert ja.job_get(h, "old") is None
    assert "old" not in json.load(open(h.JOBS_FILE))


def test_get_loads_from_file(h):
    json.dump({"p": {"id": "p", "status": "running", "ts": time.time(), "sid": "q", "text": "x"}},
              open(h.JOBS_FILE, "w"))
    assert ja.job_get(h, "p")["status"] == "running"


# ---------- list ----------
def test_list_sorted_desc_and_limited(h):
    now = time.time()
    for i in range(5):
        _mk(h, "j%d" % i, ts=now + i, text="t%d" % i, result={"engine": "e%d" % i})
    h._JOB_KEEP_LIST = 3
    r = ja.job_list(h)
    assert r["ok"] is True and r["count"] == 5
    assert [x["id"] for x in r["jobs"]] == ["j4", "j3", "j2"]
    assert r["jobs"][0] == {"id": "j4", "status": "queued", "sid": "s", "preview": "t4",
                            "ms": None, "engine": "e4"}


def test_list_empty_and_no_result_engine_none(h):
    assert ja.job_list(h) == {"ok": True, "count": 0, "jobs": []}
    _mk(h)
    assert ja.job_list(h)["jobs"][0]["engine"] is None


def test_list_purges(h):
    _mk(h, "old", status="done", ts=1)
    _mk(h, "new")
    r = ja.job_list(h)
    assert r["count"] == 1 and r["jobs"][0]["id"] == "new"


# ---------- cancel ----------
def test_cancel_unknown(h):
    assert ja.job_cancel(h, "x") == {"ok": False, "err": "no job", "id": "x"}
    assert ja.job_cancel(h, None)["id"] == ""


@pytest.mark.parametrize("st", ["done", "failed", "cancelled"])
def test_cancel_finished_noop(h, st):
    j = _mk(h, status=st)
    r = ja.job_cancel(h, "j1")
    assert r == {"ok": True, "id": "j1", "status": st, "note": "vec zavrsen"}
    assert j["cancel"] is False


def test_cancel_running_sets_flag_saves_and_writes_stop_file(h, tmp_path):
    j = _mk(h, status="running", sid="sess")
    r = ja.job_cancel(h, "j1")
    assert r == {"ok": True, "id": "j1", "status": "cancelled", "sid": "sess"}
    assert j["cancel"] is True and j["status"] == "cancelled"
    assert json.load(open(h.JOBS_FILE))["j1"]["cancel"] is True
    assert (tmp_path / "stop_sess").read_text().isdigit()


def test_cancel_empty_sid_no_stop_file(h, tmp_path):
    _mk(h, status="queued", sid="")
    r = ja.job_cancel(h, "j1")
    assert r["sid"] == "" and not list(tmp_path.glob("stop_*"))


def test_cancel_stop_file_error_logged(h, tmp_path):
    h._stop_file = lambda sid: str(tmp_path / "nodir" / "s")
    _mk(h, status="running")
    r = ja.job_cancel(h, "j1")
    assert r["ok"] is True
    assert any(lvl == "warn" and "JOB_CANCEL_V1" in m for lvl, m in h.logs)


# ---------- harness wrappers ----------
def test_wrapper_job_create_forwards_kwargs(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "job_create_core", lambda hh, *a, **k: calls.append((hh, a, k)) or "R")
    assert g.job_create("t", "s", max_steps=7, model="m", profile="p", tools=["x"]) == "R"
    hh, a, k = calls[0]
    assert hh is sys.modules[g.__name__]
    assert a == ("t", "s")
    assert k == {"max_steps": 7, "model": "m", "profile": "p", "tools": ["x"]}


def test_wrapper_job_create_defaults(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "job_create_core", lambda hh, *a, **k: calls.append((a, k)))
    g.job_create("t", "s")
    assert calls[0] == (("t", "s"), {"max_steps": 40, "model": None, "profile": None, "tools": None})


def test_wrapper_job_worker_forwards(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_job_worker_core", lambda hh, *a, **k: calls.append((a, k)))
    g._job_worker("j", "t", "s", 3, "m", profile="p", tools=["x"], perm_profile={"a": 1})
    assert calls[0] == (("j", "t", "s", 3, "m"),
                        {"profile": "p", "tools": ["x"], "perm_profile": {"a": 1}})
    g._job_worker("j", "t", "s", 3, "m")
    assert calls[1][1] == {"profile": None, "tools": None, "perm_profile": None}


def test_wrapper_preview_forwards_n(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_job_preview_core", lambda hh, *a, **k: calls.append((a, k)))
    g._job_preview("abc")
    g._job_preview("abc", 5)
    assert calls == [(("abc",), {"n": 120}), (("abc",), {"n": 5})]


@pytest.mark.parametrize("wrapper,core,args", [
    ("_job_pool", "_job_pool_core", ()),
    ("_job_save", "_job_save_core", ()),
    ("_job_ensure_loaded", "_job_ensure_loaded_core", ()),
    ("_job_purge", "_job_purge_core", ()),
    ("job_get", "job_get_core", ("j",)),
    ("job_list", "job_list_core", ()),
    ("job_cancel", "job_cancel_core", ("j",)),
])
def test_wrapper_simple_delegation(monkeypatch, wrapper, core, args):
    calls = []
    monkeypatch.setattr(g, core, lambda hh, *a, **k: calls.append((hh, a, k)) or "ret")
    assert getattr(g, wrapper)(*args) == "ret"
    assert calls == [(sys.modules[g.__name__], args, {})]


def test_wrapper_core_functions_are_module_functions():
    assert g.job_create_core is ja.job_create
    assert g._job_worker_core is ja.job_worker
    assert g.job_cancel_core is ja.job_cancel
    assert g._job_pool_core is ja.job_pool
