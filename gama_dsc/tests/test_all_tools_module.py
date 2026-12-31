"""Offline characterization tests for gama_all_tools.all_tools and harness wrapper g.all_tools."""
import sys
import types

import gama_all_tools as mod
import gama_harness as g


def T(name, **kw):
    d = {"type": "function", "function": {"name": name, "description": "d-" + name,
                                          "parameters": {"type": "object", "properties": {}}}}
    d["function"].update(kw)
    return d


def names(res):
    return [(t.get("function") or {}).get("name") for t in res]


class FakeMgr:
    def __init__(self, defs=(), boom=False):
        self._defs = list(defs)
        self.boom = boom

    def defs(self):
        if self.boom:
            raise RuntimeError("defs boom")
        return list(self._defs)


def make_harness(tools=(), mcp_tools=(), mcp_names=None, profile="full", external=False,
                 superadmin=False, no_limit=False, alias=None, blocked=(), allowed=(),
                 mgr=None, env=None, reload_exc=None, load_exc=None, **over):
    log = []
    mcp_tools = list(mcp_tools)
    if mcp_names is None:
        mcp_names = {n for n in names(mcp_tools) if n}

    def reload_():
        log.append("reload")
        if reload_exc:
            raise reload_exc

    def load():
        log.append("load")
        if load_exc:
            raise load_exc

    def get_mgr():
        log.append("mgr")
        return mgr

    h = types.SimpleNamespace(
        TOOLS=list(tools), MCP_TOOLS=mcp_tools, MCP_NAMES=set(mcp_names),
        PRODUCT_ALLOWED_TOOLS=set(allowed), _ALIAS_TOOLS=dict(alias or {}),
        _PUBLIC_BLOCKED_TOOLS=set(blocked),
        _external_profile=lambda: external, _mcp_mgr=get_mgr,
        _no_limit=lambda: no_limit, _plugin_maybe_reload=reload_,
        _profile=lambda: profile, _superadmin=lambda: superadmin,
        load_mcp_tools=load, os=types.SimpleNamespace(environ=dict(env or {})),
        log=log)
    for k, v in over.items():
        setattr(h, k, v)
    return h


MEM = ["memory_search", "memory_write", "memory_read", "kb"]
EXTRA_ON = {"GAMA_EXTRA_MCP": "1"}


def test_base_tools_only_adds_memory_schemas():
    r = mod.all_tools(make_harness(tools=[T("a"), T("b")]))
    assert isinstance(r, list)
    assert names(r) == ["a", "b"] + MEM


def test_empty_everything_returns_memory_only():
    assert names(mod.all_tools(make_harness())) == MEM


def test_memory_schema_shape():
    d = {t["function"]["name"]: t for t in mod.all_tools(make_harness())}
    assert d["memory_search"]["type"] == "function"
    assert d["memory_search"]["function"]["parameters"]["required"] == ["query", "k"]
    assert d["memory_search"]["function"]["parameters"]["type"] == "object"
    assert d["memory_write"]["function"]["parameters"]["required"] == ["topic", "fact"]
    assert d["memory_read"]["function"]["parameters"]["required"] == ["id_or_ref"]
    assert d["kb"]["function"]["parameters"]["properties"]["query"] == {"type": "string"}


def test_memory_not_duplicated_when_present():
    h = make_harness(tools=[T("kb", description="mine")], mcp_tools=[T("memory_read")])
    r = mod.all_tools(h)
    assert names(r) == ["kb", "memory_search", "memory_write", "memory_read"]
    assert r[0]["function"]["description"] == "mine"


def test_mcp_precedence_over_tools_same_name():
    h = make_harness(tools=[T("x", description="native"), T("y")],
                     mcp_tools=[T("x", description="mcp")])
    r = mod.all_tools(h)
    assert names(r) == ["y"] + MEM + ["x"]
    assert r[-1]["function"]["description"] == "mcp"


def test_native_wins_over_mcp():
    h = make_harness(tools=[T("browser", description="native"), T("z")],
                     mcp_tools=[T("browser", description="mcp"), T("other")])
    r = mod.all_tools(h)
    assert names(r) == ["browser", "z"] + MEM + ["other"]
    assert r[0]["function"]["description"] == "native"


def test_native_wins_additions_all_groups():
    for n in ("pdf_forms", "dev_run", "skill_load", "lsp_hover", "cache_clear", "mcp_oauth", "lsp_rename"):
        h = make_harness(tools=[T(n, description="n")], mcp_tools=[T(n, description="m")])
        r = [t for t in mod.all_tools(h) if t["function"]["name"] == n]
        assert len(r) == 1 and r[0]["function"]["description"] == "n"


def test_mcp_ordering_base_before_extra():
    h = make_harness(tools=[T("a")], mcp_tools=[T("m1"), T("m2")])
    assert names(mod.all_tools(h)) == ["a"] + MEM + ["m1", "m2"]


def test_mcp_names_filters_tools_only():
    h = make_harness(tools=[T("a"), T("b")], mcp_tools=[], mcp_names={"a"})
    assert names(mod.all_tools(h)) == ["b"] + MEM


def test_tool_without_name_kept_in_base():
    h = make_harness(tools=[{"type": "function"}, {"function": None}])
    r = mod.all_tools(h)
    assert len(r) == 6
    assert r[0] == {"type": "function"}


def test_tools_entry_function_none_kept():
    assert len(mod.all_tools(make_harness(tools=[{"function": None}]))) == 5


def test_reload_and_load_called_in_order():
    h = make_harness()
    mod.all_tools(h)
    assert h.log[:2] == ["reload", "load"]


def test_reload_and_load_errors_swallowed():
    h = make_harness(tools=[T("a")], reload_exc=RuntimeError("r"), load_exc=ValueError("l"))
    assert names(mod.all_tools(h)) == ["a"] + MEM
    assert h.log[:2] == ["reload", "load"]


def test_external_profile_filters_allowed_and_plugins():
    h = make_harness(tools=[T("ok"), T("plugin__p"), T("nope")], mcp_tools=[T("m1")],
                     external=True, allowed={"ok"})
    assert names(mod.all_tools(h)) == ["ok", "plugin__p", "m1"]


def test_external_profile_excludes_blocked_and_dupes_in_extra():
    h = make_harness(tools=[T("ok")], mcp_tools=[T("ok"), T("bad"), T("good")],
                     external=True, allowed={"ok"}, blocked={"bad"})
    assert names(mod.all_tools(h)) == ["ok", "good"]


def test_external_profile_no_memory_alias_hidden_filter_or_mgr():
    h = make_harness(tools=[T("web"), T("t")], mcp_tools=[T("codex")], external=True,
                     allowed={"web"}, alias={"al": "web"}, env=EXTRA_ON, mgr=FakeMgr([T("zz")]))
    assert names(mod.all_tools(h)) == ["web", "codex"]
    assert "mgr" not in h.log
    assert h.log[:2] == ["reload", "load"]


def test_external_profile_empty():
    assert mod.all_tools(make_harness(external=True)) == []


def test_hidden_filtered_in_non_full_profile():
    hidden = ["web", "sbrowse", "code", "opencode", "codex", "claude_ask", "crew", "fanout", "hands"]
    h = make_harness(tools=[T(n) for n in hidden] + [T("keep")],
                     mcp_tools=[T("persona"), T("mkeep")], profile="general")
    assert names(mod.all_tools(h)) == ["keep"] + MEM + ["mkeep"]


def test_full_profile_shows_hidden():
    h = make_harness(tools=[T("web"), T("deep_research")], mcp_tools=[T("codex")], profile="full")
    assert names(mod.all_tools(h)) == ["web", "deep_research"] + MEM + ["codex"]


def test_research_hidden_unless_general():
    base = dict(tools=[T("deep_research"), T("research"), T("k")])
    assert names(mod.all_tools(make_harness(profile="general", **base))) == \
        ["deep_research", "research", "k"] + MEM
    assert names(mod.all_tools(make_harness(profile="lite", **base))) == ["k"] + MEM


def test_superadmin_bypasses_hidden():
    h = make_harness(tools=[T("web"), T("research"), T("k")], profile="lite", superadmin=True)
    assert names(mod.all_tools(h)) == ["web", "research", "k"] + MEM


def test_no_limit_bypasses_hidden():
    h = make_harness(tools=[T("codex"), T("deep_research")], profile="lite", no_limit=True)
    assert names(mod.all_tools(h)) == ["codex", "deep_research"] + MEM


def test_extra_mcp_env_disabled_values_do_not_call_mgr():
    for v in ("", "0", "false", "OFF", "no", "  "):
        h = make_harness(env={"GAMA_EXTRA_MCP": v}, mgr=FakeMgr([T("e")]))
        assert names(mod.all_tools(h)) == MEM
        assert "mgr" not in h.log


def test_extra_mcp_env_missing():
    h = make_harness(mgr=FakeMgr([T("e")]))
    mod.all_tools(h)
    assert "mgr" not in h.log


def test_extra_mcp_adds_new_defs_skips_existing():
    h = make_harness(tools=[T("a")], mcp_tools=[T("m")], env=EXTRA_ON,
                     mgr=FakeMgr([T("a"), T("m"), T("new"), T("kb")]))
    r = mod.all_tools(h)
    assert names(r) == ["a"] + MEM + ["m", "new"]
    assert "mgr" in h.log


def test_extra_mcp_defs_dedupe_only_against_initial_set():
    h = make_harness(env={"GAMA_EXTRA_MCP": "yes"}, mgr=FakeMgr([T("d"), T("d")]))
    assert names(mod.all_tools(h)).count("d") == 2


def test_extra_mcp_manager_none_ok():
    h = make_harness(tools=[T("a")], env=EXTRA_ON, mgr=None)
    assert names(mod.all_tools(h)) == ["a"] + MEM
    assert "mgr" in h.log


def test_extra_mcp_manager_errors_swallowed():
    h = make_harness(tools=[T("a")], env=EXTRA_ON, mgr=FakeMgr(boom=True))
    assert names(mod.all_tools(h)) == ["a"] + MEM

    def bad():
        raise RuntimeError("x")
    h = make_harness(tools=[T("a")], env=EXTRA_ON, _mcp_mgr=bad)
    assert names(mod.all_tools(h)) == ["a"] + MEM


def test_extra_mcp_defs_not_hidden_filtered():
    h = make_harness(profile="lite", env=EXTRA_ON, mgr=FakeMgr([T("codex")]))
    assert names(mod.all_tools(h)) == MEM + ["codex"]


def test_alias_added_to_base_with_description_and_params():
    params = {"type": "object", "properties": {"q": {"type": "string"}}}
    h = make_harness(tools=[T("target", description="X" * 300, parameters=params)],
                     alias={"al": "target"})
    r = mod.all_tools(h)
    assert names(r) == ["target"] + MEM + ["al"]
    f = r[-1]["function"]
    assert r[-1]["type"] == "function"
    assert f["description"] == "(alias za target) " + "X" * 180
    assert f["parameters"] is params


def test_alias_missing_target_skipped():
    h = make_harness(tools=[T("a")], alias={"al": "nothere"})
    assert "al" not in names(mod.all_tools(h))


def test_alias_existing_name_not_overridden():
    h = make_harness(tools=[T("a"), T("al", description="own")], alias={"al": "a"})
    r = mod.all_tools(h)
    assert names(r).count("al") == 1
    assert [t for t in r if t["function"]["name"] == "al"][0]["function"]["description"] == "own"


def test_alias_to_mcp_and_memory_targets():
    h = make_harness(mcp_tools=[T("m")], alias={"am": "m", "ak": "kb"})
    assert names(mod.all_tools(h)) == MEM + ["am", "ak", "m"]


def test_alias_target_filtered_out_means_no_alias():
    h = make_harness(tools=[T("web")], profile="lite", alias={"w2": "web"})
    assert names(mod.all_tools(h)) == MEM


def test_alias_missing_parameters_default():
    h = make_harness(tools=[{"type": "function", "function": {"name": "t"}}], alias={"al": "t"})
    r = mod.all_tools(h)
    assert r[-1]["function"] == {"name": "al", "description": "(alias za t) ",
                                 "parameters": {"type": "object", "properties": {}}}


def test_alias_errors_swallowed():
    h = make_harness(tools=[T("a")])
    h._ALIAS_TOOLS = None  # .items() raises AttributeError, swallowed
    assert names(mod.all_tools(h)) == ["a"] + MEM


def test_result_shape_and_inputs_not_mutated():
    h = make_harness(tools=[T("a")], mcp_tools=[T("m")])
    r = mod.all_tools(h)
    assert isinstance(r, list) and all(isinstance(t, dict) for t in r)
    r.append("x")
    assert names(h.TOOLS) == ["a"] and names(h.MCP_TOOLS) == ["m"]


def test_missing_dep_raises_attribute_error():
    h = make_harness()
    del h._profile
    try:
        mod.all_tools(h)
        assert False, "expected AttributeError"
    except AttributeError:
        pass


def test_wrapper_forwards_module_object(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "all_tools_core", lambda hh: seen.append(hh) or ["sentinel"])
    assert g.all_tools() == ["sentinel"]
    assert seen == [sys.modules["gama_harness"]]


def test_wrapper_propagates_exception(monkeypatch):
    def boom(hh):
        raise RuntimeError("core boom")
    monkeypatch.setattr(g, "all_tools_core", boom)
    try:
        g.all_tools()
        assert False, "expected RuntimeError"
    except RuntimeError as e:
        assert str(e) == "core boom"


def test_wrapper_uses_live_harness_state(monkeypatch):
    monkeypatch.setattr(g, "TOOLS", [T("live_a")])
    monkeypatch.setattr(g, "MCP_TOOLS", [T("live_m")])
    monkeypatch.setattr(g, "MCP_NAMES", {"live_m"})
    monkeypatch.setattr(g, "_ALIAS_TOOLS", {})
    monkeypatch.setattr(g, "_external_profile", lambda: False)
    monkeypatch.setattr(g, "_profile", lambda: "full")
    monkeypatch.setattr(g, "_no_limit", lambda: False)
    monkeypatch.setattr(g, "_superadmin", lambda: False)
    monkeypatch.setattr(g, "_plugin_maybe_reload", lambda: None)
    monkeypatch.setattr(g, "load_mcp_tools", lambda: None)
    monkeypatch.delenv("GAMA_EXTRA_MCP", raising=False)
    assert names(g.all_tools()) == ["live_a"] + MEM + ["live_m"]
