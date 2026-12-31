"""Offline characterization tests for gama_parallel_ro_maybe.parallel_ro_maybe."""
import concurrent.futures as cfx
import os
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gama_parallel_ro_maybe as mod  # noqa: E402


class FakeFuture:
    def __init__(self, fn, args=()):
        self.exc = None
        self.val = None
        self.timeouts = []
        try:
            self.val = fn(*args)
        except BaseException as e:  # noqa: BLE001
            self.exc = e

    def result(self, timeout=None):
        self.timeouts.append(timeout)
        if self.exc is not None:
            raise self.exc
        return self.val


class FakeExecutor:
    instances = []

    def __init__(self, max_workers=None):
        self.max_workers = max_workers
        self.futures = []
        self.shutdown_calls = []
        self.fail_submit_at = None
        FakeExecutor.instances.append(self)

    def submit(self, fn, *args):
        if self.fail_submit_at is not None and len(self.futures) == self.fail_submit_at:
            self.futures.append(None)
            raise RuntimeError("pool broken")
        f = FakeFuture(fn, args)
        self.futures.append(f)
        return f

    def shutdown(self, wait=True):
        self.shutdown_calls.append(wait)


@pytest.fixture(autouse=True)
def stub_executor(monkeypatch):
    FakeExecutor.instances = []
    monkeypatch.setattr(cfx, "ThreadPoolExecutor", FakeExecutor)
    monkeypatch.delenv("GAMA_PARALLEL_RO_WAIT", raising=False)


def make_h(**kw):
    logs = []
    calls = []

    def exec_one(nm, aa):
        calls.append((nm, aa))
        return {"ok": True, "name": nm, "args": aa}

    h = types.SimpleNamespace(
        _PARALLEL_RO_MAX=4,
        _deadline_hit=lambda sid: False,
        _exec_ro_one=exec_one,
        _parallel_readonly_on=lambda: True,
        _ro_eligible=lambda tc: (tc["n"], tc.get("a", {})) if tc.get("ro", True) else None,
        log=lambda *a, **k: logs.append(a),
        os=os,
        stop_requested=lambda sid: False,
    )
    for k, v in kw.items():
        setattr(h, k, v)
    h.logs = logs
    h.calls = calls
    return h


def tcs(n, ro=None):
    return [{"n": "t%d" % i, "a": {"i": i}, "ro": (ro is None or i in ro)} for i in range(n)]


def test_disabled_noop():
    h = make_h(_parallel_readonly_on=lambda: False)
    store = {}
    assert mod.parallel_ro_maybe(h, tcs(3), 0, store, "s") is None
    assert store == {} and h.calls == [] and FakeExecutor.instances == []


def test_start_in_store_noop():
    h = make_h()
    store = {0: "x"}
    mod.parallel_ro_maybe(h, tcs(3), 0, store, "s")
    assert store == {0: "x"} and h.calls == []


def test_deadline_gate():
    h = make_h(_deadline_hit=lambda sid: True)
    store = {}
    mod.parallel_ro_maybe(h, tcs(3), 0, store, "s")
    assert store == {} and FakeExecutor.instances == []


def test_stop_gate():
    h = make_h(stop_requested=lambda sid: True)
    store = {}
    mod.parallel_ro_maybe(h, tcs(3), 0, store, "s")
    assert store == {} and FakeExecutor.instances == []


def test_gate_exception_ignored_and_proceeds():
    def boom(sid):
        raise ValueError("x")

    h = make_h(_deadline_hit=boom)
    store = {}
    mod.parallel_ro_maybe(h, tcs(2), 0, store, "s")
    assert set(store) == {0, 1}


def test_fewer_than_two_items_noop():
    h = make_h()
    store = {}
    mod.parallel_ro_maybe(h, tcs(1), 0, store, "s")
    assert store == {} and FakeExecutor.instances == []
    mod.parallel_ro_maybe(h, tcs(3, ro={0}), 0, store, "s")
    assert store == {} and FakeExecutor.instances == []


def test_ineligible_stops_scan():
    h = make_h()
    store = {}
    mod.parallel_ro_maybe(h, tcs(5, ro={0, 1, 3, 4}), 0, store, "s")
    assert sorted(store) == [0, 1]
    assert [c[0] for c in h.calls] == ["t0", "t1"]


def test_store_hit_stops_scan_and_start_offset():
    h = make_h()
    store = {3: "pre"}
    mod.parallel_ro_maybe(h, tcs(6), 1, store, "s")
    assert sorted(store) == [1, 2, 3]
    assert store[3] == "pre"
    assert [c[0] for c in h.calls] == ["t1", "t2"]


def test_max_clamps_items_and_workers():
    h = make_h(_PARALLEL_RO_MAX=3)
    store = {}
    mod.parallel_ro_maybe(h, tcs(10), 0, store, "s")
    assert sorted(store) == [0, 1, 2]
    assert FakeExecutor.instances[0].max_workers == 3


def test_workers_min_of_items():
    h = make_h(_PARALLEL_RO_MAX=8)
    mod.parallel_ro_maybe(h, tcs(3), 0, {}, "s")
    assert FakeExecutor.instances[0].max_workers == 3


def test_results_order_and_content():
    h = make_h()
    store = {}
    mod.parallel_ro_maybe(h, tcs(3), 0, store, "s")
    assert list(store) == [0, 1, 2]
    assert store[1] == {"ok": True, "name": "t1", "args": {"i": 1}}


def test_start_as_string_int_coerced():
    h = make_h()
    store = {}
    mod.parallel_ro_maybe(h, tcs(3), "1", store, "s")
    assert sorted(store) == [1, 2]


@pytest.mark.parametrize("env,expected", [
    (None, 40.0), ("5", 5.0), ("0.1", 1.0), ("500", 90.0), ("abc", 40.0),
])
def test_wait_env_clamp(monkeypatch, env, expected):
    if env is not None:
        monkeypatch.setenv("GAMA_PARALLEL_RO_WAIT", env)
    h = make_h()
    mod.parallel_ro_maybe(h, tcs(2), 0, {}, "s")
    ex = FakeExecutor.instances[0]
    assert [f.timeouts for f in ex.futures] == [[expected], [expected]]


def test_worker_exception_stored():
    def exec_one(nm, aa):
        if nm == "t1":
            raise RuntimeError("kaput " + "x" * 300)
        return {"ok": True}

    h = make_h(_exec_ro_one=exec_one)
    store = {}
    mod.parallel_ro_maybe(h, tcs(3), 0, store, "s")
    assert store[0] == {"ok": True} and store[2] == {"ok": True}
    r = store[1]
    assert r["ok"] is False and r["err"].startswith("PARALLEL_READONLY_V1 timeout/err: kaput")
    assert r["timeout"] is False
    assert len(r["err"]) <= len("PARALLEL_READONLY_V1 timeout/err: ") + 160


def test_timeout_flag_set():
    def exec_one(nm, aa):
        raise TimeoutError("Timeout waiting")

    h = make_h(_exec_ro_one=exec_one)
    store = {}
    mod.parallel_ro_maybe(h, tcs(2), 0, store, "s")
    assert store[0]["timeout"] is True and store[1]["timeout"] is True


def test_submit_failure_recorded_and_others_continue():
    orig_init = FakeExecutor.__init__

    def init(self, max_workers=None):
        orig_init(self, max_workers)
        self.fail_submit_at = 1

    FakeExecutor.__init__ = init
    try:
        h = make_h()
        store = {}
        mod.parallel_ro_maybe(h, tcs(3), 0, store, "s")
    finally:
        FakeExecutor.__init__ = orig_init
    assert store[1] == {"ok": False, "err": "PARALLEL_READONLY_V1 submit: pool broken"}
    assert store[0]["ok"] is True and store[2]["ok"] is True


def test_shutdown_nowait_called():
    h = make_h()
    mod.parallel_ro_maybe(h, tcs(2), 0, {}, "s")
    assert FakeExecutor.instances[0].shutdown_calls == [False]


def test_shutdown_exception_swallowed(monkeypatch):
    def bad_shutdown(self, wait=True):
        raise RuntimeError("no")

    monkeypatch.setattr(FakeExecutor, "shutdown", bad_shutdown)
    h = make_h()
    store = {}
    mod.parallel_ro_maybe(h, tcs(2), 0, store, "s")
    assert len(store) == 2 and h.logs


def test_batch_log():
    h = make_h()
    mod.parallel_ro_maybe(h, tcs(3), 1, {}, "s")
    assert h.logs == [("PARALLEL_READONLY_V1: batch n=2 start=1",)]


def test_log_failure_swallowed():
    def badlog(*a, **k):
        raise RuntimeError("log")

    h = make_h(log=badlog)
    store = {}
    mod.parallel_ro_maybe(h, tcs(2), 0, store, "s")
    assert len(store) == 2


def test_outer_exception_logged_warn():
    def bad_elig(tc):
        raise KeyError("bang")

    h = make_h(_ro_eligible=bad_elig)
    store = {}
    assert mod.parallel_ro_maybe(h, tcs(3), 0, store, "s") is None
    assert store == {}
    assert len(h.logs) == 1
    msg, lvl = h.logs[0]
    assert msg.startswith("PARALLEL_READONLY_V1 skip: ") and "bang" in msg and lvl == "warn"


def test_outer_exception_with_failing_log_silent():
    def bad_on():
        raise RuntimeError("x")

    def badlog(*a, **k):
        raise RuntimeError("l")

    h = make_h(_parallel_readonly_on=bad_on, log=badlog)
    assert mod.parallel_ro_maybe(h, tcs(2), 0, {}, "s") is None


def test_context_copy_failure_falls_back(monkeypatch):
    import contextvars

    def bad_copy():
        raise RuntimeError("ctx")

    monkeypatch.setattr(contextvars, "copy_context", bad_copy)
    h = make_h()
    store = {}
    mod.parallel_ro_maybe(h, tcs(2), 0, store, "s")
    assert len(store) == 2 and all(v["ok"] for v in store.values())


def test_sid_forwarded_to_gates():
    seen = []
    h = make_h(_deadline_hit=lambda sid: seen.append(("d", sid)) or False,
               stop_requested=lambda sid: seen.append(("s", sid)) or False)
    mod.parallel_ro_maybe(h, tcs(2), 0, {}, "SID9")
    assert seen == [("d", "SID9"), ("s", "SID9")]


def test_wrapper_forwarding(monkeypatch):
    """Harness wrapper passes its own module as `harness` to the core (checked via source)."""
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    assert "from gama_parallel_ro_maybe import parallel_ro_maybe as _parallel_ro_maybe_core" in src
    assert ("def _parallel_ro_maybe(tool_calls, start, store, sid):\n"
            "    return _parallel_ro_maybe_core(sys.modules[__name__], tool_calls, start, store, sid)") in src


def test_wrapper_forwarding_runtime(monkeypatch):
    try:
        import gama_harness as gh
    except Exception as e:  # heavy import may fail offline
        pytest.skip("gama_harness import unavailable: %r" % (e,))
    got = []
    monkeypatch.setattr(gh, "_parallel_ro_maybe_core",
                        lambda *a: got.append(a) or "R")
    store = {}
    assert gh._parallel_ro_maybe([1], 0, store, "s") == "R"
    assert got == [(sys.modules["gama_harness"], [1], 0, store, "s")]
