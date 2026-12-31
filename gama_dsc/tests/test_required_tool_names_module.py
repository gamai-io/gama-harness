"""Offline characterization tests for gama_required_tool_names.required_tool_names."""
import os
import re
import sys
import types

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import gama_required_tool_names as mod  # noqa: E402


def _fn(name):
    return {"type": "function", "function": {"name": name}}


ALL_NAMES = [
    "hc", "fleet_status", "fleet_resources", "vision", "see", "ssh", "run", "shell",
    "fs_read", "fs_write", "fs_edit", "fs_glob", "fs_grep", "sql", "sql_schema",
    "memory_search", "memory_read", "memory_write", "agent_types", "subagent",
    "subagent_batch", "opencode_cli", "pypi_stats", "web_search", "test_run", "make_pdf",
]


ALWAYS = {"memory_search", "memory_read", "memory_write", "agent_types", "subagent",
          "subagent_batch", "opencode_cli"}


def make_h(names=ALL_NAMES, hint="", hits=False, tools=None):
    h = types.SimpleNamespace()
    h.TOOLS = tools if tools is not None else [_fn(n) for n in names]
    h._intent_tool_hint = lambda t: hint
    h._re = re
    h.node_hits = lambda t: hits
    return h


@pytest.fixture(autouse=True)
def stub_intent(monkeypatch):
    gi = types.ModuleType("gama_intent")
    gi.classify = lambda t: {}
    monkeypatch.setitem(sys.modules, "gama_intent", gi)
    return gi


def test_empty_and_none_text_returns_empty_set():
    h = make_h(names=["hc", "run"])
    assert mod.required_tool_names(h, "") == set()
    assert mod.required_tool_names(h, None) == set()
    assert isinstance(mod.required_tool_names(h, ""), set)


def test_plain_text_no_match():
    assert mod.required_tool_names(make_h(), "dobar dan, kako si") == ALWAYS


def test_explicit_pozovi_alat():
    r = mod.required_tool_names(make_h(), "Pozovi alat hc sada")
    assert r == ALWAYS | {"hc"}


@pytest.mark.parametrize("phrase", [
    "alat web_search", "tool web_search", "pozovi web_search", "koristi web_search",
    "preko web_search", "using web_search", "call web_search", "tool `web_search`",
    "tool 'web_search'", 'tool "web_search"',
])
def test_explicit_prefixes(phrase):
    assert mod.required_tool_names(make_h(), phrase) == ALWAYS | {"web_search"}


def test_explicit_unknown_name_ignored():
    assert mod.required_tool_names(make_h(), "pozovi alat nepostoji") == ALWAYS


def test_call_syntax():
    assert mod.required_tool_names(make_h(), "radi test_run(x)") == ALWAYS | {"test_run"}
    assert mod.required_tool_names(make_h(), "radi test_run (x)") == ALWAYS | {"test_run"}
    assert mod.required_tool_names(make_h(), "radi nepoznat(x)") == ALWAYS


def test_case_insensitive_and_multiple_and_dedupe():
    r = mod.required_tool_names(make_h(), "Pozovi alat MAKE_PDF, pa tool make_pdf, make_pdf(1) i call test_run")
    assert r == ALWAYS | {"make_pdf", "test_run"}


def test_always_keep_when_known_not_triggered_by_text_only():
    # memory/subagent tools are always kept when available
    assert mod.required_tool_names(make_h(), "nista posebno") == ALWAYS


def test_brain_keywords_add_group():
    r = mod.required_tool_names(make_h(), "pogledaj mozak i cluster")
    assert r == {"memory_search", "memory_read", "memory_write", "hc", "fleet_status", "ssh",
                 "subagent", "subagent_batch", "agent_types", "opencode_cli"}


def test_brain_group_filters_by_known():
    r = mod.required_tool_names(make_h(names=["hc", "run"]), "brain")
    assert r == {"hc"}


def test_pypi_group():
    r = mod.required_tool_names(make_h(), "koliko je pypistats download")
    assert r == ALWAYS | {"pypi_stats", "shell", "run"}


def test_sql_file_group():
    r = mod.required_tool_names(make_h(), "izračunaj sumu iz data.csv")
    assert r == ALWAYS | {"run", "shell", "fs_read", "fs_write", "fs_edit", "fs_glob", "fs_grep", "sql", "sql_schema"}


@pytest.mark.parametrize("txt", ["open x.db", "select a", "create table t", "see summary.json", "x.log", "izracunaj"])
def test_sql_triggers(txt):
    assert "fs_read" in mod.required_tool_names(make_h(), txt)


def test_node_hits_true():
    r = mod.required_tool_names(make_h(hits=True), "bilo sta")
    assert r == ALWAYS | {"hc", "fleet_status", "fleet_resources", "vision", "see"}


@pytest.mark.parametrize("txt", ["flota", "masina", "screenshot", "ekran", "windows", "inventory", "racunar"])
def test_node_words(txt):
    assert "fleet_status" in mod.required_tool_names(make_h(), txt)


def test_node_hits_receives_text_and_exception_swallowed():
    seen = []
    h = make_h()

    def boom(t):
        seen.append(t)
        raise RuntimeError("x")

    h.node_hits = boom
    assert mod.required_tool_names(h, "nesto") == ALWAYS
    assert seen == ["nesto"]


def test_intent_hint_domain_mapping():
    h = make_h(hint="use fs_read and web_search or run")
    r = mod.required_tool_names(h, "zadatak")
    assert r == ALWAYS | {"fs_read", "web_search", "run"}


def test_intent_hint_only_known_and_listed():
    h = make_h(names=["fs_read", "custom_tool"], hint=["fs_read", "custom_tool", "web_search"])
    assert mod.required_tool_names(h, "x") == {"fs_read"}


def test_intent_hint_error_swallowed():
    h = make_h()

    def boom(t):
        raise ValueError

    h._intent_tool_hint = boom
    assert mod.required_tool_names(h, "pozovi alat hc") == ALWAYS | {"hc"}


def test_intent_hint_none_swallowed():
    h = make_h(hint=None)
    assert mod.required_tool_names(h, "x") == ALWAYS


def test_classifier_tool(stub_intent):
    stub_intent.classify = lambda t: {"tool": "make_pdf"}
    assert mod.required_tool_names(make_h(), "x") == ALWAYS | {"make_pdf"}


def test_classifier_unknown_none_and_error(stub_intent):
    stub_intent.classify = lambda t: {"tool": "zzz"}
    assert mod.required_tool_names(make_h(), "x") == ALWAYS
    stub_intent.classify = lambda t: None
    assert mod.required_tool_names(make_h(), "x") == ALWAYS

    def boom(t):
        raise RuntimeError

    stub_intent.classify = boom
    assert mod.required_tool_names(make_h(), "pozovi alat run") == ALWAYS | {"run"}


def test_tools_shapes():
    tools = [
        {"name": "flat_tool"},
        {"function": {"name": "hc"}},
        {"function": None, "name": "run"},
        {"function": {}},
        "notadict",
        42,
    ]
    h = make_h(tools=tools)
    r = mod.required_tool_names(h, "tool flat_tool; tool hc; tool run")
    assert r == {"flat_tool", "hc", "run"}


def test_tools_none_or_empty():
    assert mod.required_tool_names(make_h(tools=[]), "pozovi alat hc") == set()
    h = make_h()
    h.TOOLS = None
    assert mod.required_tool_names(h, "pozovi alat hc") == set()


def test_tools_tuple_ok():
    h = make_h()
    h.TOOLS = tuple([_fn("hc")])
    assert mod.required_tool_names(h, "tool hc") == {"hc"}


def test_non_str_text_coerced():
    assert mod.required_tool_names(make_h(), 123) == ALWAYS


def test_missing_attribute_raises_attribute_error():
    h = make_h()
    del h.node_hits
    with pytest.raises(AttributeError):
        mod.required_tool_names(h, "x")


def test_outer_failure_returns_empty_set():
    h = make_h()
    h._re = None  # re.finditer on None -> AttributeError, caught by outer except
    assert mod.required_tool_names(h, "pozovi alat hc") == set()


def test_combined_order_independent_union():
    h = make_h(hint="web_search", hits=True)
    r = mod.required_tool_names(h, "pozovi alat make_pdf za flotu")
    assert {"make_pdf", "web_search", "hc", "see"} <= r


def test_wrapper_forwarding(monkeypatch):
    gh = pytest.importorskip("gama_harness")
    calls = []

    def fake(h, text):
        calls.append((h, text))
        return {"sentinel"}

    monkeypatch.setattr(gh, "_required_tool_names_core", fake)
    assert gh._required_tool_names("abc") == {"sentinel"}
    assert calls == [(sys.modules[gh.__name__], "abc")]
