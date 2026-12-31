"""Offline characterization tests for gama_run_agent_capped.run_agent_capped and harness wrapper g._run_agent_capped."""
import sys
import threading
import types

import pytest

import gama_run_agent_capped as m
import gama_harness as g


class CV:
    def __init__(self):
        self.vals = []

    def set(self, v):
        self.vals.append(v)


class Thr:
    """threading stand-in recording Thread kwargs; runs target synchronously or simulates a hang."""

    def __init__(self, hang=False):
        self.hang = hang
        self.created = []
        self.joins = []
        outer = self

        class Thread:
            def __init__(s, target=None, daemon=None, name=None):
                s.target, s.daemon, s.name = target, daemon, name
                outer.created.append(s)
                s.started = False

            def start(s):
                s.started = True
                if not outer.hang:
                    s.target()

            def join(s, t=None):
                outer.joins.append(t)

            def is_alive(s):
                return outer.hang

        self.Thread = Thread


def make(run_agent=None, hang=False, **over):
    logs = []
    calls = {"dl": [], "ov_set": [], "rq_set": [], "sid": [], "run": []}

    def default_run(text, sid=None, max_steps=None, model=None):
        calls["run"].append((text, sid, max_steps, model))
        return {"answer": "ok:" + text}

    ns = types.SimpleNamespace(
        _CUR_SID_V=CV(),
        _deadline_mark=lambda sid: calls["dl"].append(sid),
        _model_override_get=lambda: "",
        _model_override_set=lambda v: calls["ov_set"].append(v),
        _req_model_get=lambda: "",
        _req_model_set=lambda v: calls["rq_set"].append(v),
        _set_cur_sid=lambda s: calls["sid"].append(s),
        log=lambda msg, lvl="info": logs.append((msg, lvl)),
        run_agent=run_agent or default_run,
        threading=Thr(hang=hang),
    )
    for k, v in over.items():
        setattr(ns, k, v)
    return ns, logs, calls


@pytest.fixture(autouse=True)
def p0(monkeypatch):
    fake = types.SimpleNamespace(allow_nested=lambda label="": True)
    monkeypatch.setitem(sys.modules, "gama_p0", fake)
    return fake


def test_success_returns_result_and_thread_shape():
    ns, logs, c = make()
    r = m.run_agent_capped(ns, "hi", "s1")
    assert r == {"answer": "ok:hi"}
    th = ns.threading.created[0]
    assert th.daemon is True and th.name == "agent-retry" and th.started
    assert ns.threading.joins == [45.0]
    assert c["run"] == [("hi", "s1", 12, None)]
    assert logs == [] and c["dl"] == []


def test_custom_steps_timeout_label():
    ns, logs, c = make()
    m.run_agent_capped(ns, "t", "s", max_steps=3, timeout=7, label="x" * 30)
    assert c["run"][0][2] == 3
    assert ns.threading.joins == [7.0]
    assert ns.threading.created[0].name == "agent-" + "x" * 12


def test_sid_set_and_contextvar():
    ns, logs, c = make()
    m.run_agent_capped(ns, "t", 123)
    assert ns._CUR_SID_V.vals == ["123"]
    assert c["sid"] == ["123"]
    assert c["run"][0][1] == 123


def test_no_sid_skips_sid_setters():
    ns, logs, c = make()
    m.run_agent_capped(ns, "t", None)
    assert ns._CUR_SID_V.vals == [] and c["sid"] == []
    assert c["ov_set"] == [None] and c["rq_set"] == [""]


def test_setter_errors_swallowed():
    def boom(*a):
        raise RuntimeError("x")

    ns, logs, c = make(_set_cur_sid=boom, _model_override_set=boom, _req_model_set=boom)
    ns._CUR_SID_V = types.SimpleNamespace(set=boom)
    assert m.run_agent_capped(ns, "t", "s") == {"answer": "ok:t"}


def test_model_explicit_wins_and_propagates():
    ns, logs, c = make(_model_override_get=lambda: "ov", _req_model_get=lambda: "rq")
    m.run_agent_capped(ns, "t", "s", model="  explicit  ")
    assert c["run"][0][3] == "explicit"
    assert c["ov_set"] == ["explicit"] and c["rq_set"] == ["explicit"]


def test_model_override_beats_request():
    ns, logs, c = make(_model_override_get=lambda: "ov", _req_model_get=lambda: "rq")
    m.run_agent_capped(ns, "t", "s")
    assert c["run"][0][3] == "ov"


def test_model_request_fallback():
    ns, logs, c = make(_req_model_get=lambda: " rq ")
    m.run_agent_capped(ns, "t", "s")
    assert c["run"][0][3] == "rq" and c["rq_set"] == ["rq"]


def test_model_blank_becomes_none():
    ns, logs, c = make(_model_override_get=lambda: "   ")
    m.run_agent_capped(ns, "t", "s")
    assert c["run"][0][3] is None
    assert c["ov_set"] == [None] and c["rq_set"] == [""]


def test_model_getter_exception_gives_none():
    def boom():
        raise RuntimeError

    ns, logs, c = make(_model_override_get=boom)
    m.run_agent_capped(ns, "t", "s")
    assert c["run"][0][3] is None


def test_run_agent_exception_logged_returns_none():
    def bad(*a, **k):
        raise ValueError("y" * 300)

    ns, logs, c = make(run_agent=bad)
    assert m.run_agent_capped(ns, "t", "s", label="L") is None
    assert len(logs) == 1
    msg, lvl = logs[0]
    assert lvl == "warn" and msg.startswith("AGENT_CAPPED_V1 L greska: ") and msg.endswith("y" * 160)
    assert "y" * 161 not in msg


def test_empty_exception_message_not_logged():
    def bad(*a, **k):
        raise ValueError("")

    ns, logs, c = make(run_agent=bad)
    assert m.run_agent_capped(ns, "t", "s") is None
    assert logs == []


def test_timeout_marks_deadline_logs_returns_none():
    ns, logs, c = make(hang=True)
    assert m.run_agent_capped(ns, "t", "sid9", timeout=2.6, label="lbl") is None
    assert c["dl"] == ["sid9"]
    assert logs == [("AGENT_CAPPED_V1 lbl: prekoraceno 3s -> zadrzavam prethodni odgovor", "warn")]
    assert ns.threading.joins == [2.6]


def test_timeout_deadline_mark_error_swallowed():
    def boom(s):
        raise RuntimeError

    ns, logs, c = make(hang=True, _deadline_mark=boom)
    assert m.run_agent_capped(ns, "t", "s") is None
    assert len(logs) == 1


def test_none_result_passthrough():
    ns, logs, c = make(run_agent=lambda *a, **k: None)
    assert m.run_agent_capped(ns, "t", "s") is None and logs == []


def test_nested_budget_denied(monkeypatch):
    seen = []
    monkeypatch.setitem(sys.modules, "gama_p0",
                        types.SimpleNamespace(allow_nested=lambda l: seen.append(l) or False))
    ns, logs, c = make()
    assert m.run_agent_capped(ns, "t", "s", label="bonus") is None
    assert seen == ["bonus"] and c["run"] == [] and ns.threading.created == []
    assert logs == [("P0_NESTED_BUDGET_V1: skip bonus (budzet potrosen)", "warn")]


def test_nested_budget_error_ignored(monkeypatch):
    def boom(l):
        raise RuntimeError

    monkeypatch.setitem(sys.modules, "gama_p0", types.SimpleNamespace(allow_nested=boom))
    ns, logs, c = make()
    assert m.run_agent_capped(ns, "t", "s") == {"answer": "ok:t"}


def test_real_threading_runs_and_times_out():
    ns, logs, c = make()
    ns.threading = threading
    assert m.run_agent_capped(ns, "t", "s", timeout=5) == {"answer": "ok:t"}
    ev = threading.Event()
    ns2, logs2, c2 = make(run_agent=lambda *a, **k: ev.wait(5))
    ns2.threading = threading
    try:
        assert m.run_agent_capped(ns2, "t", "s", timeout=0.05) is None
        assert c2["dl"] == ["s"]
    finally:
        ev.set()


def test_wrapper_defaults_forwarding(monkeypatch):
    got = []
    monkeypatch.setattr(g, "_run_agent_capped_core",
                        lambda *a, **k: got.append((a, k)) or "R")
    assert g._run_agent_capped("txt", "sid") == "R"
    a, k = got[0]
    assert a[0] is sys.modules[g.__name__] and a[1:] == ("txt", "sid")
    assert k == {"max_steps": 12, "timeout": 45.0, "label": "retry", "model": None}


def test_wrapper_keyword_forwarding(monkeypatch):
    got = []
    monkeypatch.setattr(g, "_run_agent_capped_core",
                        lambda *a, **k: got.append((a, k)) or None)
    g._run_agent_capped("t", sid="S", max_steps=3, timeout=1.5, label="z", model="m")
    a, k = got[0]
    assert a[1:] == ("t", "S")
    assert k == {"max_steps": 3, "timeout": 1.5, "label": "z", "model": "m"}


def test_wrapper_core_is_module_function():
    assert g._run_agent_capped_core is m.run_agent_capped
