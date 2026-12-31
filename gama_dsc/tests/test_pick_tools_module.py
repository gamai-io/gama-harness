"""Offline characterization tests for gama_pick_tools.pick_tools."""

import sys
import types

import pytest

import gama_pick_tools as mod


def _tool(name):
    return {"function": {"name": name}}


def _harness(tools=None, all_result=None, fold=None, all_tools=None):
    tools = [_tool("fallback_a"), {"name": "fallback_b"}] if tools is None else tools
    all_result = [] if all_result is None else all_result
    fold = (lambda value: value) if fold is None else fold
    all_tools = (lambda: all_result) if all_tools is None else all_tools
    # Keep the three live module dependencies explicit in the fake namespace.
    return types.SimpleNamespace(TOOLS=tools, _folda=fold, all_tools=all_tools)


def _names(result):
    return [(item.get("function") or {}).get("name") for item in result]


ALL = [
    _tool("memory_read"),
    _tool("unrelated"),
    {"name": "skill_load"},
    _tool("memory_search"),
    _tool("skill_find"),
    _tool("skill"),
    _tool("memory_write"),
    _tool("gama_ask"),
    _tool("sql"),
    _tool("web_search"),
]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("POKRENI PYTEST", ["dev_run", "test_run", "fs_read"]),
        ("skill vještin", ["skill_load", "skill_find", "skill"]),
        ("pošalji poruku botu", ["wa_send", "wa_read", "wa_status"]),
        ("izračunaj PDV", ["kalkul", "sql", "gama_ask"]),
        ("generiši sliku", ["image", "media", "doc"]),
    ],
)
def test_text_variants_route_through_folda(text, expected):
    """The fold is the only text normalization dependency of the module."""
    # The intentionally small matching groups below exercise the fallback-to-all
    # rule too; a route is filtered only when it finds at least three tools.
    group = {
        "POKRENI PYTEST": ("dev_run", "test_run", "fs_read"),
        "skill vještin": ("skill_load", "skill_find", "skill"),
        "pošalji poruku botu": ("wa_send", "wa_read", "wa_status"),
        "izračunaj PDV": ("kalkul", "sql", "gama_ask"),
        "generiši sliku": ("image", "media", "doc"),
    }[text]
    at = [_tool("noise")] + [_tool(name) for name in group] + [_tool("tail")]
    result = mod.pick_tools(_harness(all_result=at), text)
    assert _names(result) == expected


@pytest.mark.parametrize("text", ["", None, "zdravo", "vjestina bez alata", "подршка"])
def test_negative_none_and_unicode_nonmatches_use_default_route(text):
    at = [_tool("gama_ask"), _tool("memory_search"), _tool("memory_read"), _tool("web_search")]
    result = mod.pick_tools(_harness(all_result=at), text)
    assert _names(result) == ["gama_ask", "memory_search", "memory_read", "web_search"]


def test_selection_preserves_live_order_and_does_not_duplicate_requested_names():
    at = [_tool("fs_write"), _tool("fs_read"), _tool("dev_run"), _tool("test_run"), _tool("dev_run")]
    result = mod.pick_tools(_harness(all_result=at), "pokreni test")
    assert result == at
    assert _names(result) == ["fs_write", "fs_read", "dev_run", "test_run", "dev_run"]


def test_fewer_than_three_matches_returns_exact_all_tools_result():
    at = [_tool("kalkul"), _tool("other"), _tool("tail")]
    assert mod.pick_tools(_harness(all_result=at), "pdv") is at


def test_all_tools_exception_returns_copy_of_live_tools():
    tools = [_tool("one"), {"malformed": True}]

    def boom():
        raise RuntimeError("offline")

    result = mod.pick_tools(_harness(tools=tools, all_tools=boom), "hello")
    assert result == tools
    assert result is not tools
    assert result[0] is tools[0]


def test_missing_or_malformed_tools_are_only_observed_on_fallback():
    with pytest.raises(AttributeError):
        mod.pick_tools(
            types.SimpleNamespace(_folda=lambda value: value, all_tools=lambda: (_ for _ in ()).throw(ValueError())),
            "hello",
        )

    malformed = [None, {"unexpected": "shape"}]
    with pytest.raises(AttributeError):
        mod.pick_tools(_harness(tools=malformed, all_result=malformed), "hello")


@pytest.mark.parametrize("all_result", [None, {"function": {"name": "x"}}, [None, _tool("x"), _tool("y")]])
def test_non_list_all_tools_shapes_are_not_normalized(all_result):
    all_tools = lambda: all_result
    with pytest.raises((AttributeError, TypeError)):
        mod.pick_tools(_harness(all_tools=all_tools), "hello")


def test_folda_is_called_with_lowercased_text_and_its_errors_propagate():
    calls = []

    def fold(value):
        calls.append(value)
        return "pdv"

    at = [_tool("kalkul"), _tool("sql"), _tool("gama_ask")]
    assert _names(mod.pick_tools(_harness(all_result=at, fold=fold), "PDV")) == ["kalkul", "sql", "gama_ask"]
    assert calls == ["pdv"]

    def bad_fold(value):
        raise LookupError("bad fold")

    with pytest.raises(LookupError):
        mod.pick_tools(_harness(all_result=at, fold=bad_fold), "pdv")


def test_tool_dict_shapes_match_only_function_name():
    at = [{"name": "not_selected"}, _tool("skill_load"), _tool("skill_find"), _tool("skill")]
    result = mod.pick_tools(_harness(all_result=at), "skill")
    assert _names(result) == ["skill_load", "skill_find", "skill"]


def test_harness_wrapper_forwards_live_module_and_text(monkeypatch):
    import gama_harness as gh

    calls = {}

    def fake(harness, text):
        calls.update(harness=harness, text=text)
        return {"ok": True}

    monkeypatch.setattr(gh, "pick_tools_core", fake)
    assert gh.pick_tools("unicode čćž") == {"ok": True}
    assert calls == {"harness": sys.modules["gama_harness"], "text": "unicode čćž"}
