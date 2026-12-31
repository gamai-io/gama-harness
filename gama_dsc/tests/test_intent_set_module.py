"""Offline characterization tests for gama_intent_set.intent_set and harness wrapper g._intent_set."""
import re
import sys
import threading
import types

import pytest

import gama_intent_set as mod
import gama_harness as g


class _FakeTP:
    """Stand-in for gama_turnplan (module imports it inside the function)."""

    def __init__(self, plan=None, llm_enabled=False, llm_plan=None, llm_raises=False,
                 classify_raises=False):
        self.plan = plan if plan is not None else {"kind": "chat", "allow_write": False}
        self.llm_enabled = llm_enabled
        self.llm_plan = llm_plan
        self.llm_raises = llm_raises
        self.classify_raises = classify_raises
        self.calls = []

    def _intent_llm_enabled(self):
        return self.llm_enabled

    def classify_with_llm(self, text, fn, sid=""):
        self.calls.append(("llm", text, fn, sid))
        if self.llm_raises:
            raise RuntimeError("boom")
        return self.llm_plan

    def classify(self, text, sid=""):
        self.calls.append(("classify", text, sid))
        if self.classify_raises:
            raise RuntimeError("classify boom")
        return dict(self.plan)


def _ns(**kw):
    logs = []
    d = dict(
        _INTENT_BY_SID={},
        _INTENT_BY_SID_ORDER=[],
        _INTENT_TLS=threading.local(),
        _LOOP_GUARD={},
        _REP_G={},
        _intent_llm_call=lambda *a, **k: "",
        _no_limit=lambda: False,
        _product_desktop=lambda: False,
        _re=re,
        _superadmin=lambda sid=None: False,
        log=lambda m: logs.append(m),
    )
    d.update(kw)
    ns = types.SimpleNamespace(**d)
    ns.logs = logs
    return ns


@pytest.fixture
def tp(monkeypatch):
    def _install(**kw):
        f = _FakeTP(**kw)
        monkeypatch.setitem(sys.modules, "gama_turnplan", f)
        return f
    return _install


def test_basic_shape_and_tls(tp):
    f = tp(plan={"kind": "chat", "allow_write": False})
    ns = _ns()
    p = mod.intent_set(ns, "hello", sid="s1")
    assert p["_text"] == "hello"
    assert p["_sid"] == "s1"
    assert p["_turnplan_allow_write"] is False
    assert p["allow_write"] is False
    assert ns._INTENT_TLS.plan is p
    assert ns._INTENT_BY_SID["s1"] is p
    assert ns._INTENT_BY_SID_ORDER == ["s1"]
    assert f.calls == [("classify", "hello", "s1")]


@pytest.mark.parametrize("text,exp", [("", ""), ("   ", "   "), (None, "")])
def test_empty_whitespace_text(tp, text, exp):
    tp()
    ns = _ns()
    p = mod.intent_set(ns, text, sid="s")
    assert p["_text"] == exp


def test_text_truncated_500_and_sid_80(tp):
    tp()
    ns = _ns()
    p = mod.intent_set(ns, "x" * 900, sid="y" * 200)
    assert len(p["_text"]) == 500
    assert p["_sid"] == "y" * 80
    assert ("y" * 80) in ns._INTENT_BY_SID


def test_sid_none_not_stored(tp):
    f = tp()
    ns = _ns()
    p = mod.intent_set(ns, "t")
    assert p["_sid"] == ""
    assert ns._INTENT_BY_SID == {} and ns._INTENT_BY_SID_ORDER == []
    assert ns._INTENT_TLS.plan is p
    assert f.calls == [("classify", "t", "")]


def test_sid_explicit_vs_empty_string(tp):
    tp()
    ns = _ns()
    mod.intent_set(ns, "t", sid="")
    assert ns._INTENT_BY_SID == {}
    mod.intent_set(ns, "t", sid="abc")
    assert list(ns._INTENT_BY_SID) == ["abc"]


def test_allow_write_preserved_in_turnplan_key(tp):
    tp(plan={"kind": "x", "allow_write": True})
    p = mod.intent_set(_ns(), "t", sid="s")
    assert p["_turnplan_allow_write"] is True


def test_existing_turnplan_key_not_overwritten(tp):
    tp(plan={"kind": "x", "allow_write": False, "_turnplan_allow_write": "keep"})
    p = mod.intent_set(_ns(), "t", sid="s")
    assert p["_turnplan_allow_write"] == "keep"


def test_superadmin_forces_write_non_code(tp):
    tp(plan={"kind": "chat", "allow_write": False})
    ns = _ns(_superadmin=lambda sid=None: sid == "root")
    p = mod.intent_set(ns, "t", sid="root")
    assert p["allow_write"] is True
    assert p["_turnplan_allow_write"] is False
    assert "allowed_gates" not in p
    p2 = mod.intent_set(ns, "t", sid="other")
    assert p2["allow_write"] is False


def test_superadmin_code_fix_adds_gates_sorted(tp):
    tp(plan={"kind": "code_fix", "allow_write": False, "allowed_gates": ["zzz", "judge"]})
    ns = _ns(_superadmin=lambda sid=None: True)
    p = mod.intent_set(ns, "t", sid="s")
    assert p["allowed_gates"] == sorted(
        {"zzz", "judge", "write_force", "code_work", "no_diff_hard", "repro", "test_tampered"})


def test_no_limit_artifact_app_adds_gates(tp):
    tp(plan={"kind": "chat", "artifact": "app", "allow_write": False})
    ns = _ns(_no_limit=lambda: True)
    p = mod.intent_set(ns, "t", sid="s")
    assert p["allow_write"] is True
    assert "write_force" in p["allowed_gates"]


def test_no_limit_artifact_other_no_gates(tp):
    tp(plan={"kind": "chat", "artifact": "doc", "allow_write": False})
    p = mod.intent_set(_ns(_no_limit=lambda: True), "t", sid="s")
    assert p["allow_write"] is True
    assert "allowed_gates" not in p


def test_superadmin_exception_swallowed(tp):
    tp(plan={"kind": "chat", "allow_write": False})

    def boom(sid=None):
        raise RuntimeError("x")
    p = mod.intent_set(_ns(_superadmin=boom), "t", sid="s")
    assert p["allow_write"] is False


def test_desktop_overrides_limits(tp):
    tp(plan={"kind": "chat", "allow_write": False})
    ns = _ns(_product_desktop=lambda: True)
    p = mod.intent_set(ns, "hello there", sid="s")
    assert p["allow_write"] is True
    assert p["allow_shell"] is True
    assert p["max_llm_calls"] == 200
    assert p["max_tool_calls"] == 400
    assert p["budget_s"] == 7200
    assert "allowed_gates" not in p
    assert "needs_repo" not in p
    assert p["_turnplan_allow_write"] is False


@pytest.mark.parametrize("kind", ["code_fix", "code_read", "action"])
def test_desktop_needs_repo_by_kind(tp, kind):
    tp(plan={"kind": kind, "allow_write": False})
    p = mod.intent_set(_ns(_product_desktop=lambda: True), "hello", sid="s")
    assert p["needs_repo"] is True
    if kind == "code_fix":
        assert "write_force" in p["allowed_gates"]
    else:
        assert "allowed_gates" not in p


@pytest.mark.parametrize("text", [
    "open main.py", "check app.js", "x.ts", "the REPO", "fajl", "a file", "a/b",
    "popravi ovo", "FIX it", "a bug", "run test", "kod", "some code",
])
def test_desktop_regex_needs_repo_positive(tp, text):
    tp(plan={"kind": "chat", "allow_write": False})
    p = mod.intent_set(_ns(_product_desktop=lambda: True), text, sid="s")
    assert p["needs_repo"] is True


@pytest.mark.parametrize("text", ["hello world", "", "prefix", "debug"])
def test_desktop_regex_needs_repo_negative(tp, text):
    # note "test" has no word boundary so substrings like "contest" match; these avoid it
    tp(plan={"kind": "chat", "allow_write": False})
    p = mod.intent_set(_ns(_product_desktop=lambda: True), text, sid="s")
    assert "needs_repo" not in p


def test_desktop_artifact_code_gates_and_repo(tp):
    tp(plan={"kind": "chat", "artifact": "code", "allow_write": False,
             "allowed_gates": ["a"]})
    p = mod.intent_set(_ns(_product_desktop=lambda: True), "hi", sid="s")
    assert p["needs_repo"] is True
    assert p["allowed_gates"] == sorted(
        {"a", "write_force", "code_work", "no_diff_hard", "repro", "judge", "test_tampered"})


def test_desktop_exception_swallowed(tp):
    tp(plan={"kind": "chat", "allow_write": False})

    def boom():
        raise RuntimeError("x")
    p = mod.intent_set(_ns(_product_desktop=boom), "hi", sid="s")
    assert p["allow_write"] is False


def test_loop_and_repeat_guard_cleared_for_sid(tp):
    tp()
    ns = _ns(
        _REP_G={"rep:s1|a": 1, "rep:s1|b": 2, "rep:s10|a": 3, "rep:s2|a": 4, "other": 5},
        _LOOP_GUARD={"s1": 1, "s2": 2},
    )
    mod.intent_set(ns, "t", sid="s1")
    assert ns._REP_G == {"rep:s10|a": 3, "rep:s2|a": 4, "other": 5}
    assert ns._LOOP_GUARD == {"s2": 2}


def test_guards_untouched_without_sid(tp):
    tp()
    ns = _ns(_REP_G={"rep:s1|a": 1}, _LOOP_GUARD={"s1": 1})
    mod.intent_set(ns, "t")
    assert ns._REP_G == {"rep:s1|a": 1}
    assert ns._LOOP_GUARD == {"s1": 1}


def test_guard_exception_swallowed(tp):
    tp()

    class Bad(dict):
        def keys(self):
            raise RuntimeError("x")
    ns = _ns(_REP_G=Bad())
    p = mod.intent_set(ns, "t", sid="s")
    assert p["_sid"] == "s"


def test_llm_disabled_not_called(tp):
    f = tp(llm_enabled=False)
    mod.intent_set(_ns(), "t", sid="s")
    assert [c[0] for c in f.calls] == ["classify"]


def test_llm_success_used_without_classify(tp):
    f = tp(llm_enabled=True, llm_plan={"kind": "llm", "allow_write": True})
    llm = lambda *a, **k: "{}"
    ns = _ns(_intent_llm_call=llm)
    p = mod.intent_set(ns, "t", sid="s")
    assert p["kind"] == "llm"
    assert p["_turnplan_allow_write"] is True
    assert f.calls == [("llm", "t", llm, "s")]


def test_llm_returns_none_falls_back(tp):
    f = tp(llm_enabled=True, llm_plan=None, plan={"kind": "fb", "allow_write": False})
    p = mod.intent_set(_ns(), "t", sid="s")
    assert p["kind"] == "fb"
    assert [c[0] for c in f.calls] == ["llm", "classify"]


def test_llm_error_falls_back(tp):
    f = tp(llm_enabled=True, llm_raises=True, plan={"kind": "fb", "allow_write": False})
    p = mod.intent_set(_ns(), "t", sid="s")
    assert p["kind"] == "fb"
    assert [c[0] for c in f.calls] == ["llm", "classify"]


def test_classify_error_returns_none_and_clears_tls(tp):
    tp(classify_raises=True)
    ns = _ns()
    ns._INTENT_TLS.plan = {"old": 1}
    assert mod.intent_set(ns, "t", sid="s") is None
    assert ns._INTENT_TLS.plan is None
    assert ns._INTENT_BY_SID == {}
    assert ns.logs == []


def test_non_dict_plan_returns_none(tp, monkeypatch):
    f = tp()
    f.classify = lambda text, sid="": "notadict"
    ns = _ns()
    assert mod.intent_set(ns, "t", sid="s") is None
    assert ns._INTENT_TLS.plan is None


def test_missing_turnplan_returns_none(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_turnplan", None)  # import raises ImportError
    ns = _ns()
    assert mod.intent_set(ns, "t", sid="s") is None
    assert ns._INTENT_TLS.plan is None


def test_intent_dict_update_existing_keeps_order(tp):
    tp(plan={"kind": "a", "allow_write": False})
    ns = _ns()
    p1 = mod.intent_set(ns, "t", sid="s1")
    mod.intent_set(ns, "t", sid="s2")
    p3 = mod.intent_set(ns, "t", sid="s1")
    assert ns._INTENT_BY_SID_ORDER == ["s1", "s2"]
    assert ns._INTENT_BY_SID["s1"] is p3 and p3 is not p1


def test_intent_dict_eviction_over_512(tp):
    tp()
    ns = _ns()
    for i in range(512):
        mod.intent_set(ns, "t", sid="s%d" % i)
    assert len(ns._INTENT_BY_SID) == 512
    mod.intent_set(ns, "t", sid="new")
    assert len(ns._INTENT_BY_SID) == 512
    assert "s0" not in ns._INTENT_BY_SID
    assert ns._INTENT_BY_SID_ORDER[0] == "s1"
    assert ns._INTENT_BY_SID_ORDER[-1] == "new"
    mod.intent_set(ns, "t", sid="new2")
    assert "s1" not in ns._INTENT_BY_SID
    assert len(ns._INTENT_BY_SID_ORDER) == 512


def test_log_line_format(tp):
    tp(plan={"kind": "k", "allow_write": False, "artifact": "doc", "lang": "sr",
             "needs_repo": False, "allowed_gates": ["b", "a"], "budget_s": 30, "why": "because"})
    ns = _ns()
    mod.intent_set(ns, "t", sid="s" * 60)
    assert ns.logs == [
        "INTENT_V1 kind=k allow_write=False artifact=doc lang=sr needs_repo=False "
        "gates=b,a budget=30s why=because sid=" + "s" * 40]


def test_log_defaults_when_missing(tp):
    tp(plan={})
    ns = _ns()
    mod.intent_set(ns, "t")
    assert ns.logs == [
        "INTENT_V1 kind=None allow_write=None artifact=None lang=None needs_repo=None "
        "gates=- budget=Nones why=None sid="]


def test_log_failure_swallowed(tp):
    tp()

    def badlog(m):
        raise RuntimeError("x")
    p = mod.intent_set(_ns(log=badlog), "t", sid="s")
    assert p["_sid"] == "s"


def test_wrapper_default_sid_none(monkeypatch):
    seen = []

    def fake(h, text, sid=None):
        seen.append((h, text, sid))
        return "R"
    monkeypatch.setattr(g, "_intent_set_core", fake)
    assert g._intent_set("hello") == "R"
    assert seen == [(sys.modules[g.__name__], "hello", None)]


def test_wrapper_positional_and_keyword_sid(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_intent_set_core",
                        lambda h, text, sid=None: seen.append((text, sid)) or "R")
    g._intent_set("a", "s1")
    g._intent_set("b", sid="s2")
    assert seen == [("a", "s1"), ("b", "s2")]
