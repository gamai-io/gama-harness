"""Batch 184 offline tests: ambient agent temperature (contextvar) + llm wrappers + tool_subagent scope."""
import os
import sys
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gama_core.agent import agent_profile as ap
from gama_core.llm.llm_chat import llm_chat
from gama_core.llm.llm_chat_stream import llm_chat_stream
from gama_core.tools import tool_subagent as gts

import test_batch183_agent_profile_queue as t183

MSGS = [{"role": "user", "content": "hi"}]


def test_default_ambient_none():
    assert ap.current_temperature() is None
    assert ap.effective_temperature() is None
    assert ap.effective_temperature(None) is None


def test_scope_sets_and_resets():
    with ap.temperature_scope(0.7) as v:
        assert v == 0.7
        assert ap.current_temperature() == 0.7
        assert ap.effective_temperature() == 0.7
    assert ap.current_temperature() is None


def test_scope_resets_on_exception():
    with pytest.raises(RuntimeError):
        with ap.temperature_scope(1.2):
            assert ap.current_temperature() == 1.2
            raise RuntimeError("boom")
    assert ap.current_temperature() is None


def test_scope_nested_restores_outer():
    with ap.temperature_scope(0.3):
        with ap.temperature_scope(1.5):
            assert ap.current_temperature() == 1.5
        assert ap.current_temperature() == 0.3
    assert ap.current_temperature() is None


def test_scope_invalid_becomes_none():
    with ap.temperature_scope(0.5):
        with ap.temperature_scope("abc") as v:
            assert v is None and ap.current_temperature() is None
        assert ap.current_temperature() == 0.5


def test_explicit_wins_and_zero_valid():
    with ap.temperature_scope(0.9):
        assert ap.effective_temperature(0.2) == 0.2
        assert ap.effective_temperature(0) == 0
        assert ap.effective_temperature(None) == 0.9
    with ap.temperature_scope(0):
        assert ap.current_temperature() == 0.0
        assert ap.effective_temperature() == 0.0
        assert ap.effective_temperature() is not None


# ---- llm wrappers ----
def _fake_h(rec):
    def core(messages, **kw):
        rec.append(dict(kw))
        return {"ok": True, "content": "x"}

    return types.SimpleNamespace(
        _cost_track=lambda r, m: None,
        _llm_chat_core=core, _llm_chat_stream_core=core,
        _model_canonical=lambda: "m0", _model_fail_reason=lambda r: "",
        _model_fallback_mark=lambda a, b: None, _model_fallback_state=lambda: None,
        _model_fallback_target=lambda: "fb", _model_override_get=lambda: "",
        _model_override_set=lambda m: None, _model_should_fallback=lambda *a: False,
        _req_model_get=lambda: "", log=lambda m: None)


@pytest.mark.parametrize("fn", [llm_chat, llm_chat_stream])
def test_wrapper_forwards_ambient(fn):
    rec = []
    h = _fake_h(rec)
    fn(h, MSGS)
    assert rec[-1]["temperature"] is None
    with ap.temperature_scope(0.4):
        fn(h, MSGS)
        assert rec[-1]["temperature"] == 0.4
        fn(h, MSGS, temperature=1.1)
        assert rec[-1]["temperature"] == 1.1
        fn(h, MSGS, temperature=0)
        assert rec[-1]["temperature"] == 0
    with ap.temperature_scope(0):
        fn(h, MSGS)
        assert rec[-1]["temperature"] == 0.0


# ---- tool_subagent ----
@pytest.fixture
def perm(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_permission_modes", t183._FakePM())
    monkeypatch.setitem(sys.modules, "gama_permission_profiles", t183._FakePP)


def test_tool_subagent_sets_ambient_during_run(perm):
    h = t183._harness([
        {"type": "warm", "tools": ["read_file"], "mode": "subagent", "temperature": 1.3},
        {"type": "plain", "tools": ["read_file"], "mode": "subagent"},
    ])
    seen = []

    def run_bounded(task, sid=None, max_steps=None, model=None, timeout=None):
        seen.append(ap.current_temperature())
        return {"ok": True, "say": "done", "steps": 1, "engine": "e"}

    h._run_agent_bounded = run_bounded
    r = gts.tool_subagent(h, "task", agent="warm")
    assert r["ok"] is True
    assert seen == [1.3]
    assert ap.current_temperature() is None
    gts.tool_subagent(h, "task", agent="plain")
    assert seen == [1.3, None]
    assert ap.current_temperature() is None


def test_tool_subagent_resets_after_run_error(perm):
    h = t183._harness([{"type": "cold", "tools": ["read_file"], "mode": "subagent", "temperature": 0}])
    seen = []

    def run_bounded(task, **kw):
        seen.append(ap.current_temperature())
        raise RuntimeError("x")

    h._run_agent_bounded = run_bounded
    gts.tool_subagent(h, "task", agent="cold")
    assert seen == [0.0]
    assert ap.current_temperature() is None


def test_agent_bounded_worker_copies_temperature_context():
    import inspect
    from gama_core.agent import agent_bounded as ab
    src = inspect.getsource(ab.run_agent_bounded_inner)
    assert "copy_context()" in src and "args=(_w,)" in src
