"""Offline characterization tests for gama_exec_tool_cua.exec_tool_cua
and the harness wrapper g.exec_tool_cua."""
import json
import re
import types

import pytest

import gama_exec_tool_cua as m
import gama_harness as g

HOOKS = {
    "deps_scan": "_deps_scan", "testgen": "_testgen", "docs_gen": "_docs_gen",
    "gama_learn": "_gama_learn", "mandate": "_mandate", "codeloop": "_codeloop",
    "hunk_approve": "_hunk_approve", "recipe_run": "_recipe_run",
    "code_index": "_code_index", "snapshot": "_snapshot",
    "sandbox_run": "_sandbox_run", "llm_fix": "_llm_fix",
    "fix_until_green": "_fix_until_green", "review_diff": "_review_diff",
    "ci_run": "_ci_run", "market": "_market", "metrics": "_metrics",
    "cli_agent": "_cli_agent", "ast_rename": "_ast_rename",
    "repo_context": "_repo_context", "code_search_hybrid": "_code_search_hybrid",
    "interop": "_interop", "episode": "_episode", "lsp_live": "_lsp_live",
    "mcp_scope": "_mcp_scope", "hook_events": "_hook_events",
    "models": "_models_tool", "skills_import": "_skills_import",
    "pr_review": "_pr_review",
}


class _FakeOS:
    def __init__(self, env):
        self.environ = env


def _hook(ns, tool):
    def f(a):
        ns.calls.append((tool, a))
        return {"tool": tool, "args": a}
    return f


def _orig(ns):
    def f(n, a):
        ns.calls.append(("orig", n, a))
        return {"orig": n}
    return f


def _make(env=None, cua=None):
    ns = types.SimpleNamespace()
    ns.calls = []
    ns.logs = []
    for tool, attr in HOOKS.items():
        setattr(ns, attr, _hook(ns, tool))
    ns._CUA_ACTION_RE = re.compile(r"^(click|type|key)\b")
    ns._ORIG_EXEC_TOOL = _orig(ns)
    ns._cua_mod = lambda: cua
    ns.json = json
    ns.log = lambda msg, lvl="info": ns.logs.append((lvl, msg))
    ns.os = _FakeOS(env if env is not None else {})
    return ns


class _Cua:
    def __init__(self, rec=None, exc=None):
        self.rec, self.exc, self.seen = rec, exc, []

    def wrap(self, node, cmd, goal="", wait=0.0):
        self.seen.append((node, cmd, goal, wait))
        if self.exc:
            raise self.exc
        return self.rec


ENV = {"GAMA_CUA": "1"}
HC = {"cmd": "click 1", "host": "n"}


def _raise(e):
    def f(*a, **k):
        raise e
    return f


def test_hook_count():
    assert len(HOOKS) == 29


@pytest.mark.parametrize("tool", list(HOOKS))
def test_hooked_tool_dispatch(tool):
    ns = _make()
    assert m.exec_tool_cua(ns, tool, {"a": 1}) == {"tool": tool, "args": {"a": 1}}
    assert ns.calls == [(tool, {"a": 1})]


@pytest.mark.parametrize("tool", list(HOOKS))
@pytest.mark.parametrize("bad", [None, "str", [1], 5])
def test_non_dict_args_become_empty_dict(tool, bad):
    ns = _make()
    assert m.exec_tool_cua(ns, tool, bad)["args"] == {}


def test_name_coerced_via_str():
    class N:
        def __str__(self):
            return "snapshot"
    ns = _make()
    assert m.exec_tool_cua(ns, N(), {})["tool"] == "snapshot"


@pytest.mark.parametrize("name", ["unknown", "", None, "DEPS_SCAN", "deps_scan ", 123])
def test_unknown_names_passthrough(name):
    ns = _make()
    assert m.exec_tool_cua(ns, name, {"x": 1}) == {"orig": name}
    assert ns.calls == [("orig", name, {"x": 1})]


def test_passthrough_non_dict_args_unchanged():
    ns = _make()
    m.exec_tool_cua(ns, "foo", None)
    assert ns.calls == [("orig", "foo", None)]


def test_hook_exception_propagates():
    ns = _make()
    ns._deps_scan = _raise(RuntimeError("boom"))
    with pytest.raises(RuntimeError):
        m.exec_tool_cua(ns, "deps_scan", {})


def test_hc_without_env_passthrough():
    cua = _Cua({"action_ok": True, "action_result": "{}"})
    ns = _make({}, cua)
    assert m.exec_tool_cua(ns, "hc", dict(HC)) == {"orig": "hc"}
    assert cua.seen == []


def test_hc_env_not_one_passthrough():
    cua = _Cua({"action_ok": True, "action_result": "{}"})
    ns = _make({"GAMA_CUA": "0"}, cua)
    m.exec_tool_cua(ns, "hc", dict(HC))
    assert cua.seen == []


@pytest.mark.parametrize("args", [
    {"cmd": "ls", "host": "n"},
    {"cmd": "click 1"},
    {"cmd": "", "host": "n"},
    {"host": "n"},
    "click 1", None, [],
])
def test_hc_not_routed(args):
    cua = _Cua({"action_ok": True, "action_result": "{}"})
    ns = _make(ENV, cua)
    assert m.exec_tool_cua(ns, "hc", args) == {"orig": "hc"}
    assert cua.seen == []


def test_hc_cua_module_none_falls_back():
    ns = _make(ENV, None)
    assert m.exec_tool_cua(ns, "hc", dict(HC)) == {"orig": "hc"}


def test_other_tool_with_cua_not_routed():
    cua = _Cua({"action_ok": True, "action_result": "{}"})
    ns = _make(ENV, cua)
    assert m.exec_tool_cua(ns, "shell", dict(HC)) == {"orig": "shell"}
    assert cua.seen == []


def test_hc_success_dict_result():
    cua = _Cua({"action_ok": True, "action_result": '{"ok": true, "v": 1}',
                "changed": True, "file": "f.png"})
    ns = _make(ENV, cua)
    r = m.exec_tool_cua(ns, "hc", {"cmd": "click 1", "host": "n", "goal": "G"})
    assert r == {"ok": True, "v": 1, "_cua": {"changed": True, "file": "f.png"}}
    assert cua.seen == [("n", "click 1", "G", 0.7)]
    assert not any(c[0] == "orig" for c in ns.calls)


def test_hc_wait_env_and_default_goal():
    cua = _Cua({"action_ok": True, "action_result": "{}"})
    ns = _make({"GAMA_CUA": "1", "GAMA_CUA_WAIT": "2.5"}, cua)
    r = m.exec_tool_cua(ns, "hc", {"cmd": "type x", "host": "n"})
    assert cua.seen == [("n", "type x", "", 2.5)]
    assert r == {"_cua": {"changed": None, "file": None}}


def test_hc_action_ok_true_without_res_ok():
    cua = _Cua({"action_ok": True, "action_result": '{"x": 1}'})
    ns = _make(ENV, cua)
    r = m.exec_tool_cua(ns, "hc", {"cmd": "key a", "host": "n"})
    assert r["x"] == 1 and "orig" not in r


def test_hc_res_ok_true_with_action_ok_false():
    cua = _Cua({"action_ok": False, "action_result": '{"ok": true}'})
    ns = _make(ENV, cua)
    r = m.exec_tool_cua(ns, "hc", {"cmd": "key a", "host": "n"})
    assert r["ok"] is True and "_cua" in r


def test_hc_not_ok_falls_back_with_warn():
    cua = _Cua({"action_ok": False, "action_result": '{"ok": false}'})
    ns = _make(ENV, cua)
    assert m.exec_tool_cua(ns, "hc", {"cmd": "key a", "host": "n"}) == {"orig": "hc"}
    assert ns.logs and ns.logs[0][0] == "warn" and "CUA_WRAP_V1" in ns.logs[0][1]


def test_hc_non_json_result_raw_shape():
    cua = _Cua({"action_ok": True, "action_result": "x" * 600})
    ns = _make(ENV, cua)
    r = m.exec_tool_cua(ns, "hc", {"cmd": "key a", "host": "n"})
    assert r["ok"] is True and r["raw"] == "x" * 400 and "_cua" in r


def test_hc_non_json_not_ok_falls_back():
    cua = _Cua({"action_ok": False, "action_result": "garbage"})
    ns = _make(ENV, cua)
    assert m.exec_tool_cua(ns, "hc", {"cmd": "key a", "host": "n"}) == {"orig": "hc"}


def test_hc_none_action_result_uses_empty_dict():
    cua = _Cua({"action_ok": True, "action_result": None})
    ns = _make(ENV, cua)
    r = m.exec_tool_cua(ns, "hc", {"cmd": "key a", "host": "n"})
    assert r == {"_cua": {"changed": None, "file": None}}


def test_hc_non_dict_json_wrapped():
    cua = _Cua({"action_ok": True, "action_result": "[1, 2]", "changed": False})
    ns = _make(ENV, cua)
    r = m.exec_tool_cua(ns, "hc", {"cmd": "key a", "host": "n"})
    assert r == {"ok": True, "result": [1, 2], "_cua": {"changed": False, "file": None}}


def test_hc_non_dict_json_not_ok_falls_back():
    cua = _Cua({"action_ok": False, "action_result": "5"})
    ns = _make(ENV, cua)
    assert m.exec_tool_cua(ns, "hc", {"cmd": "key a", "host": "n"}) == {"orig": "hc"}


def test_hc_wrap_exception_swallowed_fallback():
    cua = _Cua(exc=ValueError("kaput"))
    ns = _make(ENV, cua)
    assert m.exec_tool_cua(ns, "hc", dict(HC)) == {"orig": "hc"}
    assert ns.logs[0][0] == "warn" and "kaput" in ns.logs[0][1]


def test_hc_bad_wait_env_swallowed_fallback():
    cua = _Cua({"action_ok": True, "action_result": "{}"})
    ns = _make({"GAMA_CUA": "1", "GAMA_CUA_WAIT": "abc"}, cua)
    assert m.exec_tool_cua(ns, "hc", dict(HC)) == {"orig": "hc"}
    assert cua.seen == [] and ns.logs


def test_hc_record_none_swallowed():
    cua = _Cua(rec=None)
    ns = _make(ENV, cua)
    assert m.exec_tool_cua(ns, "hc", dict(HC)) == {"orig": "hc"}


def test_hc_orig_exception_propagates_after_wrap_failure():
    cua = _Cua(exc=ValueError("x"))
    ns = _make(ENV, cua)
    ns._ORIG_EXEC_TOOL = _raise(KeyError("orig"))
    with pytest.raises(KeyError):
        m.exec_tool_cua(ns, "hc", dict(HC))


def test_hc_orig_receives_original_args():
    cua = _Cua({"action_ok": False, "action_result": "{}"})
    ns = _make(ENV, cua)
    a = dict(HC)
    m.exec_tool_cua(ns, "hc", a)
    assert ns.calls[-1][0] == "orig" and ns.calls[-1][2] is a


def test_missing_dep_raises_attribute_error():
    ns = _make()
    del ns._market
    with pytest.raises(AttributeError):
        m.exec_tool_cua(ns, "anything", {})


def test_wrapper_forwards_harness_module(monkeypatch):
    seen = []

    def fake(h, n, a):
        seen.append((h, n, a))
        return "R"
    monkeypatch.setattr(g, "exec_tool_cua_core", fake)
    assert g.exec_tool_cua("snapshot", {"k": 1}) == "R"
    assert seen[0][0] is g and seen[0][1:] == ("snapshot", {"k": 1})


def test_wrapper_core_is_module_function():
    assert g.exec_tool_cua_core is m.exec_tool_cua


def test_wrapper_live_hook(monkeypatch):
    monkeypatch.setattr(g, "_deps_scan", lambda a: {"seen": a})
    assert g.exec_tool_cua("deps_scan", "bad") == {"seen": {}}


def test_wrapper_live_passthrough(monkeypatch):
    monkeypatch.setattr(g, "_ORIG_EXEC_TOOL", lambda n, a: ("o", n, a))
    assert g.exec_tool_cua("zz_unknown", 3) == ("o", "zz_unknown", 3)
