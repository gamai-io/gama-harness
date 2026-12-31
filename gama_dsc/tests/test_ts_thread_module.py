"""Offline characterization tests for gama_ts_thread.ts_thread and harness wrapper (no network)."""
import os
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from gama_ts_thread import ts_thread  # noqa: E402


class FakeVar:
    def __init__(self, value=None, raise_get=False):
        self.value = value
        self.raise_get = raise_get
        self.sets = []
        self.resets = []

    def get(self):
        if self.raise_get:
            raise RuntimeError("get boom")
        return self.value

    def set(self, v):
        self.sets.append(v)
        old = self.value
        self.value = v
        return ("tok", old)

    def reset(self, tok):
        self.resets.append(tok)
        self.value = tok[1]


class FakeThread:
    instances = []

    def __init__(self, target=None, daemon=None, name=None):
        self.target = target
        self.daemon = daemon
        self.name = name
        self.started = False
        FakeThread.instances.append(self)

    def start(self):
        self.started = True

    def run(self):
        return self.target()


def make_threading():
    FakeThread.instances = []
    return types.SimpleNamespace(Thread=FakeThread)


def make_h(**over):
    h = types.SimpleNamespace(
        _BUDGET_TLS=types.SimpleNamespace(),
        _REQ_FALLBACK_MODEL_V=FakeVar(None),
        _TOOLSET_V=FakeVar(None),
        _TOOLSPEC_TLS=types.SimpleNamespace(),
        _budget_calls=[],
        _sid_calls=[],
        _sid="",
        threading=make_threading(),
    )
    h._budget_override = lambda usd, tok: h._budget_calls.append((usd, tok))
    h._cur_sid_any = lambda: h._sid
    h._set_cur_sid = lambda s: h._sid_calls.append(s)
    for k, v in over.items():
        setattr(h, k, v)
    return h


def test_returns_thread_and_defaults():
    h = make_h()
    t = ts_thread(h, lambda: None)
    assert t is FakeThread.instances[0]
    assert t.started is True
    assert t.daemon is True
    assert t.name is None


def test_daemon_and_name_forwarded():
    h = make_h()
    t = ts_thread(h, lambda: None, daemon=False, name="w1")
    assert t.daemon is False and t.name == "w1"


def test_target_called_with_args_kwargs():
    h = make_h()
    got = []
    t = ts_thread(h, lambda *a, **k: got.append((a, k)), args=(1, 2), kwargs={"x": 3})
    assert got == []  # not run until worker runs
    t.run()
    assert got == [((1, 2), {"x": 3})]


def test_none_args_kwargs_defaults():
    h = make_h()
    got = []
    t = ts_thread(h, lambda *a, **k: got.append((a, k)), args=None, kwargs=None)
    t.run()
    assert got == [((), {})]


def test_toolset_snapshot_set_in_worker_and_reset():
    h = make_h()
    orig = {"a", "b"}
    h._TOOLSET_V.value = orig
    seen = []
    t = ts_thread(h, lambda: seen.append(h._TOOLSET_V.value))
    # mutate after snapshot: worker must see snapshot
    h._TOOLSET_V.value = {"zzz"}
    t.run()
    assert seen == [{"a", "b"}]
    assert isinstance(seen[0], set)
    assert h._TOOLSET_V.sets == [{"a", "b"}]
    assert len(h._TOOLSET_V.resets) == 1
    assert h._TOOLSET_V.value == {"zzz"}  # restored to pre-set value


def test_toolset_none_not_set():
    h = make_h()
    t = ts_thread(h, lambda: None)
    t.run()
    assert h._TOOLSET_V.sets == [] and h._TOOLSET_V.resets == []


def test_toolset_get_exception_means_none():
    h = make_h(_TOOLSET_V=FakeVar(raise_get=True))
    ran = []
    t = ts_thread(h, lambda: ran.append(1))
    t.run()
    assert ran == [1]
    assert h._TOOLSET_V.sets == []


def test_toolspec_raw_propagated():
    h = make_h()
    h._TOOLSPEC_TLS.raw = "RAW"
    seen = []
    t = ts_thread(h, lambda: seen.append(getattr(h._TOOLSPEC_TLS, "raw", None)))
    h._TOOLSPEC_TLS.raw = "other"
    t.run()
    assert seen == ["RAW"]


def test_toolspec_raw_missing_not_set():
    h = make_h()
    t = ts_thread(h, lambda: None)
    t.run()
    assert not hasattr(h._TOOLSPEC_TLS, "raw")


def test_toolspec_tls_missing_attr_object_tolerated():
    # object without __dict__/getattr support => getattr default path
    h = make_h(_TOOLSPEC_TLS=object())
    ran = []
    ts_thread(h, lambda: ran.append(1)).run()
    assert ran == [1]


def test_toolspec_set_failure_ignored():
    class Ro:
        raw = "R"

        def __setattr__(self, k, v):
            raise AttributeError("ro")

    h = make_h(_TOOLSPEC_TLS=Ro())
    ran = []
    ts_thread(h, lambda: ran.append(1)).run()
    assert ran == [1]


def test_sid_propagated():
    h = make_h()
    h._sid = 12345
    t = ts_thread(h, lambda: None)
    t.run()
    assert h._sid_calls == ["12345"]


def test_sid_empty_not_set():
    h = make_h()
    h._sid = None
    ts_thread(h, lambda: None).run()
    assert h._sid_calls == []


def test_sid_getter_exception():
    h = make_h()

    def boom():
        raise RuntimeError("x")

    h._cur_sid_any = boom
    ran = []
    ts_thread(h, lambda: ran.append(1)).run()
    assert ran == [1] and h._sid_calls == []


def test_set_sid_exception_swallowed():
    h = make_h()
    h._sid = "s"

    def boom(s):
        raise RuntimeError("x")

    h._set_cur_sid = boom
    ran = []
    ts_thread(h, lambda: ran.append(1)).run()
    assert ran == [1]


def test_fallback_model_propagated():
    h = make_h(_REQ_FALLBACK_MODEL_V=FakeVar("m-x"))
    t = ts_thread(h, lambda: None)
    h._REQ_FALLBACK_MODEL_V.value = "changed"
    t.run()
    assert h._REQ_FALLBACK_MODEL_V.sets == ["m-x"]


def test_fallback_none_not_set_and_get_error():
    h = make_h()
    ts_thread(h, lambda: None).run()
    assert h._REQ_FALLBACK_MODEL_V.sets == []
    h2 = make_h(_REQ_FALLBACK_MODEL_V=FakeVar(raise_get=True))
    ts_thread(h2, lambda: None).run()
    assert h2._REQ_FALLBACK_MODEL_V.sets == []


def test_budget_override_both():
    h = make_h()
    h._BUDGET_TLS.max_usd = 1.5
    h._BUDGET_TLS.max_tokens = 1000
    ts_thread(h, lambda: None).run()
    assert h._budget_calls == [(1.5, 1000)]


def test_budget_override_partial():
    h = make_h()
    h._BUDGET_TLS.max_tokens = 7
    ts_thread(h, lambda: None).run()
    assert h._budget_calls == [(None, 7)]


def test_budget_none_no_call():
    h = make_h()
    ts_thread(h, lambda: None).run()
    assert h._budget_calls == []


def test_budget_override_error_swallowed_and_target_runs():
    h = make_h()
    h._BUDGET_TLS.max_usd = 1

    def boom(*a):
        raise RuntimeError("b")

    h._budget_override = boom
    ran = []
    ts_thread(h, lambda: ran.append(1)).run()
    assert ran == [1]


def test_budget_snapshot_taken_at_start():
    h = make_h()
    h._BUDGET_TLS.max_usd = 2
    t = ts_thread(h, lambda: None)
    h._BUDGET_TLS.max_usd = 99
    t.run()
    assert h._budget_calls == [(2, None)]


def test_worker_exception_propagates_and_toolset_reset():
    h = make_h()
    h._TOOLSET_V.value = {"a"}

    def bad():
        raise ValueError("worker")

    t = ts_thread(h, bad)
    with pytest.raises(ValueError, match="worker"):
        t.run()
    assert len(h._TOOLSET_V.resets) == 1
    assert h._TOOLSET_V.value == {"a"}


def test_reset_error_swallowed():
    h = make_h()
    h._TOOLSET_V.value = {"a"}

    def bad_reset(tok):
        raise RuntimeError("r")

    h._TOOLSET_V.reset = bad_reset
    ran = []
    ts_thread(h, lambda: ran.append(1)).run()
    assert ran == [1]


def test_missing_harness_attr_raises():
    h = make_h()
    del h._cur_sid_any
    with pytest.raises(AttributeError):
        ts_thread(h, lambda: None)


def test_thread_start_error_propagates():
    h = make_h()

    class Bad(FakeThread):
        def start(self):
            raise RuntimeError("cannot start")

    h.threading = types.SimpleNamespace(Thread=Bad)
    with pytest.raises(RuntimeError, match="cannot start"):
        ts_thread(h, lambda: None)


def test_order_sid_before_target():
    h = make_h()
    h._sid = "s"
    order = []
    h._set_cur_sid = lambda s: order.append("sid")
    h._budget_override = lambda u, t: order.append("bud")
    h._BUDGET_TLS.max_usd = 1
    ts_thread(h, lambda: order.append("target")).run()
    assert order == ["sid", "bud", "target"]


# ---- harness wrapper ----

def test_harness_wrapper_forwarding(monkeypatch):
    try:
        import gama_harness as gh
    except Exception as e:  # pragma: no cover
        pytest.skip("gama_harness not importable: %r" % (e,))
    calls = []
    sentinel = object()

    def fake_core(harness, target, args=(), kwargs=None, daemon=True, name=None):
        calls.append((harness, target, args, kwargs, daemon, name))
        return sentinel

    monkeypatch.setattr(gh, "_ts_thread_core", fake_core)
    f = lambda: None
    assert gh._ts_thread(f) is sentinel
    assert calls[-1] == (sys.modules[gh.__name__], f, (), None, True, None)
    assert gh._ts_thread(f, (1,), {"a": 2}, False, "n") is sentinel
    assert calls[-1] == (sys.modules[gh.__name__], f, (1,), {"a": 2}, False, "n")
    gh._ts_thread(f, args=(3,), kwargs={"k": 1}, daemon=False, name="kw")
    assert calls[-1][2:] == ((3,), {"k": 1}, False, "kw")
