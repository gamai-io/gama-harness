"""Offline characterization tests for gama_prune_tools.prune_tools and the harness wrapper."""
import ast
import os
import re
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import gama_prune_tools as mod  # noqa: E402

CORE = {"a%d" % i for i in range(10)}


def T(name):
    return {"type": "function", "function": {"name": name, "description": "d"}}


def filler(n, prefix="f"):
    return [T("%s%d" % (prefix, i)) for i in range(n)]


def names(tools):
    return [t["function"]["name"] for t in tools]


def make_h(external=False, core=None, mcp_names=(), mcp_tools=(), product=()):
    h = types.SimpleNamespace()
    h.MCP_NAMES = list(mcp_names)
    h.MCP_TOOLS = list(mcp_tools)
    h.PRODUCT_ALLOWED_TOOLS = set(product)
    h._PRUNE_CORE = set(CORE if core is None else core)
    h._external_profile = lambda: external
    h._re = re
    return h


def big(extra=()):
    """>26 tools including all core names."""
    return [T(n) for n in sorted(CORE)] + list(extra) + filler(30)


# ---------- native (non-external) ----------

def test_small_list_returned_as_is():
    h = make_h()
    tools = filler(26)
    out = mod.prune_tools(h, tools, "x")
    assert out == tools


def test_non_list_returned_unchanged():
    h = make_h()
    tup = tuple(filler(30))
    out = mod.prune_tools(h, tup, "x")
    # plugin pre-filter normalizes any iterable to a list before the size check
    assert isinstance(out, list) and out == list(tup)
    d = {"a": 1}
    assert mod.prune_tools(h, d, "x") is d
    assert mod.prune_tools(h, None, "x") == []


def test_large_list_pruned_to_core():
    h = make_h()
    out = mod.prune_tools(h, big(), "hello")
    assert set(names(out)) == CORE


def test_too_few_matches_returns_full_list():
    h = make_h(core={"a0", "a1"})
    tools = big()
    out = mod.prune_tools(h, tools, "hello")
    assert out is tools or out == tools


def test_exactly_eight_kept():
    h = make_h(core={"a%d" % i for i in range(8)})
    out = mod.prune_tools(h, big(), "x")
    assert len(out) == 8


def test_seven_falls_back():
    h = make_h(core={"a%d" % i for i in range(7)})
    tools = big()
    assert mod.prune_tools(h, tools, "x") == tools


@pytest.mark.parametrize("text,expected", [
    ("notion stuff", {"notion_search", "notion_read", "notion_append", "notion_create"}),
    ("screenshot", {"see", "verify_screen"}),
    ("EKRAN", {"see", "verify_screen"}),
    ("otvori excel", {"node_agent", "verify_screen", "hc", "see"}),
    ("podsjeti me", {"schedule"}),
    ("faktura", {"sql", "ponuda", "fleet_status"}),
    ("docx", {"office_edit", "pdf_read", "xlsx_read", "docx_template"}),
    ("refaktor", {"apply_patch", "git", "test_run", "repomap", "sandbox_shell"}),
    ("delegiraj", {"subagent", "subagent_batch", "agent_types", "subagent_status"}),
    ("fajl", {"pdf_read", "xlsx_read"}),
])
def test_keyword_expansion(text, expected):
    h = make_h()
    extra = [T(n) for n in sorted(expected)]
    out = mod.prune_tools(h, big(extra), text)
    assert expected <= set(names(out))
    assert "f0" not in names(out)


def test_keywords_case_insensitive_and_text_none():
    h = make_h()
    extra = [T("schedule")]
    assert "schedule" in names(mod.prune_tools(h, big(extra), "ZAKAZI"))
    assert "schedule" not in names(mod.prune_tools(h, big(extra), None))
    assert "schedule" not in names(mod.prune_tools(h, big(extra), 123))


def test_no_keyword_no_extra():
    h = make_h()
    out = mod.prune_tools(h, big([T("notion_search")]), "nothing")
    assert "notion_search" not in names(out)


def test_plugin_tools_dropped_unless_plugin_in_text():
    h = make_h()
    tools = big([T("plugin__x")])
    assert "plugin__x" not in names(mod.prune_tools(h, tools, "hi"))
    # with 'plugin' in text, plugin tool retained in list but still pruned by want
    small = [T("plugin__x"), T("a0")]
    assert names(mod.prune_tools(h, small, "PLUGIN")) == ["plugin__x", "a0"]
    assert names(mod.prune_tools(h, small, "hi")) == ["a0"]


def test_order_and_duplicates_preserved():
    h = make_h(core={"a0", "a1", "a2", "a3", "a4", "a5", "a6", "a7"})
    tools = [T("a3"), T("a0"), T("a3")] + [T("a%d" % i) for i in (1, 2, 4, 5, 6, 7)] + filler(30)
    out = mod.prune_tools(h, tools, "x")
    assert names(out)[:3] == ["a3", "a0", "a3"]
    assert len(out) == 9


def test_malformed_entries_skipped_in_pruning():
    h = make_h()
    junk = [None, {}, {"function": None}, {"function": {}}, {"function": {"name": None}}, "str", 5]
    tools = big() + junk
    # non-dict entries make the plugin filter raise -> swallowed; pruning loop tolerates them
    out = mod.prune_tools(h, tools, "x")
    assert set(names(out)) == CORE


def test_malformed_entries_dict_variants_only():
    h = make_h()
    junk = [None, {}, {"function": None}, {"function": {}}]
    out = mod.prune_tools(h, big() + junk, "x")
    assert set(names(out)) == CORE


def test_prune_core_error_returns_tools():
    h = make_h()

    class Boom:
        def __iter__(self):
            raise RuntimeError("x")
    h._PRUNE_CORE = Boom()
    tools = big()
    assert mod.prune_tools(h, tools, "x") == tools


def test_re_error_returns_tools():
    h = make_h()

    class BadRe:
        def search(self, *a, **k):
            raise RuntimeError("x")
    h._re = BadRe()
    tools = big()
    assert mod.prune_tools(h, tools, "x") == tools


def test_prune_core_list_and_frozenset():
    for core in (list(CORE), frozenset(CORE)):
        h = make_h(core=core)
        assert set(names(mod.prune_tools(h, big(), "x"))) == CORE


def test_missing_harness_attr_raises():
    h = make_h()
    del h._PRUNE_CORE
    with pytest.raises(AttributeError):
        mod.prune_tools(h, big(), "x")


# ---------- external profile ----------

def test_external_filters_to_product_allowed():
    h = make_h(external=True, product={"p1", "p2"})
    tools = [T("p1"), T("zzz"), T("p2")]
    assert names(mod.prune_tools(h, tools, "x")) == ["p1", "p2"]


def test_external_includes_mcp_names_and_tools():
    h = make_h(external=True, product={"p1"}, mcp_names=["m1"], mcp_tools=[T("m2"), {"function": None}])
    tools = [T("p1"), T("m1"), T("m2"), T("other")]
    assert names(mod.prune_tools(h, tools, "x")) == ["p1", "m1", "m2"]


def test_external_prefix_passthrough():
    h = make_h(external=True)
    tools = [T("plugin__a"), T("mcp__b"), T("other")]
    assert names(mod.prune_tools(h, tools, "x")) == ["plugin__a", "mcp__b"]


def test_external_ignores_size_and_plugin_text():
    h = make_h(external=True, product={"f1"})
    out = mod.prune_tools(h, filler(40), "no")
    assert names(out) == ["f1"]


def test_external_none_tools_returns_empty():
    h = make_h(external=True, product={"p"})
    assert mod.prune_tools(h, None, "x") == []


def test_external_empty_name_not_matched():
    h = make_h(external=True, product={"p"})
    tools = [{"function": {}}, {}, {"function": None}, T("p")]
    assert names([t for t in mod.prune_tools(h, tools, "x")]) == ["p"]


def test_external_bad_mcp_swallowed():
    h = make_h(external=True, product={"p"})
    h.MCP_NAMES = None  # set(None) -> TypeError, swallowed
    out = mod.prune_tools(h, [T("p"), T("m")], "x")
    assert names(out) == ["p"]


def test_external_product_precedence_over_native_core():
    # core names not in product list are dropped in external mode
    h = make_h(external=True, product={"p"})
    assert names(mod.prune_tools(h, [T("a0"), T("p")], "x")) == ["p"]


def test_external_malformed_entry_raises():
    h = make_h(external=True, product={"p"})
    with pytest.raises(AttributeError):
        mod.prune_tools(h, [None], "x")


def test_external_profile_callable_error_propagates():
    h = make_h()

    def boom():
        raise RuntimeError("x")
    h._external_profile = boom
    with pytest.raises(RuntimeError):
        mod.prune_tools(h, [], "x")


def test_native_empty_list():
    h = make_h()
    assert mod.prune_tools(h, [], "x") == []


# ---------- harness wrapper ----------

def _wrapper_source():
    src = open(os.path.join(ROOT, "gama_harness.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "_prune_tools":
            return ast.get_source_segment(src, node)
    raise AssertionError("wrapper not found")


def test_wrapper_forwards_module_and_args():
    calls = []

    def fake_core(harness, tools, text):
        calls.append((harness, tools, text))
        return "RESULT"

    fake_mod = types.ModuleType("fake_harness_ns")
    fake_mod._prune_tools_core = fake_core
    fake_mod.sys = sys
    sys.modules["fake_harness_ns"] = fake_mod
    try:
        ns = fake_mod.__dict__
        ns["__name__"] = "fake_harness_ns"
        exec(_wrapper_source(), ns)
        tools = [T("x")]
        assert ns["_prune_tools"](tools, "txt") == "RESULT"
        assert calls == [(fake_mod, tools, "txt")]
    finally:
        sys.modules.pop("fake_harness_ns", None)


def test_wrapper_source_binds_module_function():
    src = open(os.path.join(ROOT, "gama_harness.py"), encoding="utf-8").read()
    assert "from gama_prune_tools import prune_tools as _prune_tools_core" in src
    assert "_prune_tools_core(sys.modules[__name__], tools, text)" in src
