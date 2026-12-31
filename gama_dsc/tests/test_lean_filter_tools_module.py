"""Characterization tests for gama_lean_filter_tools.lean_filter_tools (offline, fake harness)."""
import os
import re
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gama_lean_filter_tools as mod  # noqa: E402

BASE = ["read", "write", "__SHELL__", "edit"]


def _name(t):
    if isinstance(t, dict):
        return t.get("name") or (t.get("function") or {}).get("name") or ""
    return ""


def _tool(n):
    return {"name": n}


def _harness(enabled=True, base=None, name_fn=_name):
    return types.SimpleNamespace(
        _LEAN_BASE_TOOLS=list(BASE if base is None else base),
        _lean_tool_name=name_fn,
        _lean_tools_enabled=lambda m: enabled,
        _re=re,
        os=os,
    )


def _names(out):
    return [_name(t) for t in out]


def _tools(*names):
    return [_tool(n) for n in names]


ALL = _tools("read", "write", "edit", "run", "fs_list", "memory_search", "memory_write",
             "memory_read", "web_search", "web_fetch", "sql", "sql_schema", "git", "browser",
             "subagent", "subagent_batch", "subagent_status", "agent_types", "subagent_cancel",
             "office_edit", "make_pdf", "make_doc", "make_xlsx", "pdf_read", "xlsx_read",
             "docx_template", "custom_tool")


def test_disabled_returns_original(monkeypatch):
    monkeypatch.delenv("GAMA_LEAN_MAX_TOOLS", raising=False)
    h = _harness(enabled=False)
    assert mod.lean_filter_tools(h, ALL, "x", model="small") is ALL


def test_model_none_skips_enabled_check():
    h = _harness(enabled=False)
    out = mod.lean_filter_tools(h, ALL, "", model=None)
    assert _names(out) == ["read", "write", "run", "edit"]


def test_non_list_and_empty_passthrough():
    h = _harness()
    assert mod.lean_filter_tools(h, None) is None
    t = ("a", "b")
    assert mod.lean_filter_tools(h, t) is t
    e = []
    assert mod.lean_filter_tools(h, e) is e
    assert mod.lean_filter_tools(h, "str") == "str"


def test_base_tools_kept_shell_resolved(monkeypatch):
    monkeypatch.delenv("GAMA_LEAN_MAX_TOOLS", raising=False)
    out = mod.lean_filter_tools(_harness(), ALL, "hello")
    assert _names(out) == ["read", "write", "run", "edit"]
    assert out[0] is ALL[0]


def test_shell_fallback_and_missing(monkeypatch):
    h = _harness()
    out = mod.lean_filter_tools(h, _tools("read", "shell", "zzz"), "")
    assert _names(out) == ["read", "shell"]
    out = mod.lean_filter_tools(h, _tools("read", "zzz"), "")
    assert _names(out) == ["read"]


def test_run_preferred_over_shell():
    out = mod.lean_filter_tools(_harness(), _tools("shell", "run"), "")
    assert _names(out) == ["run"]


def test_keyword_extras():
    h = _harness()
    cases = {
        "list files": ["fs_list"],
        "zapamti ovo": ["memory_search", "memory_write", "memory_read"],
        "search the web": ["web_search", "web_fetch"],
        "run sql query": ["sql", "sql_schema"],
        "git commit": ["git"],
        "delegiraj subagent": ["subagent", "subagent_batch", "subagent_status", "agent_types", "subagent_cancel"],
        "open browser": ["browser"],
        "make pdf": ["office_edit", "make_pdf", "make_doc", "make_xlsx", "pdf_read", "xlsx_read", "docx_template"],
    }
    for text, extras in cases.items():
        out = _names(mod.lean_filter_tools(h, ALL, text))
        for e in extras:
            assert e in out, (text, e)
        assert out[:4] == ["read", "write", "run", "edit"]


def test_no_keyword_no_extras():
    out = _names(mod.lean_filter_tools(_harness(), ALL, "hello world"))
    assert "sql" not in out and "git" not in out


def test_case_insensitive_and_none_text():
    h = _harness()
    assert "git" in _names(mod.lean_filter_tools(h, ALL, "GIT DIFF"))
    assert _names(mod.lean_filter_tools(h, ALL, None)) == ["read", "write", "run", "edit"]


def test_tool_name_mentioned_in_text():
    out = _names(mod.lean_filter_tools(_harness(), ALL, "use custom_tool now"))
    assert "custom_tool" in out
    # substring of identifier does not match
    out = _names(mod.lean_filter_tools(_harness(), ALL, "use custom_tools now"))
    assert "custom_tool" not in out
    # short names (<4 chars) are not auto-added
    out = _names(mod.lean_filter_tools(_harness(), _tools("read", "abc"), "abc"))
    assert out == ["read"]


def test_max_cap_and_env(monkeypatch):
    monkeypatch.setenv("GAMA_LEAN_MAX_TOOLS", "5")
    text = "git sql browser web pdf list"
    out = mod.lean_filter_tools(_harness(), ALL, text)
    assert len(out) == 5
    monkeypatch.setenv("GAMA_LEAN_MAX_TOOLS", "1")  # floor at 4
    assert len(mod.lean_filter_tools(_harness(), ALL, text)) == 4
    monkeypatch.setenv("GAMA_LEAN_MAX_TOOLS", "")  # empty -> 14
    assert len(mod.lean_filter_tools(_harness(), ALL, text)) <= 14


def test_dedupe_duplicates_and_base():
    h = _harness(base=["read", "read", "git"])
    tools = [_tool("read"), _tool("read"), _tool("git")]
    out = mod.lean_filter_tools(h, tools, "git")
    assert _names(out) == ["read", "git"]
    assert out[0] is tools[0]


def test_unknown_tools_fallback_to_head_copy():
    tools = _tools("aaaa", "bbbb", "cccc")
    out = mod.lean_filter_tools(_harness(), tools, "")
    assert out == tools and out is not tools


def test_fallback_truncated_to_max(monkeypatch):
    monkeypatch.setenv("GAMA_LEAN_MAX_TOOLS", "4")
    tools = _tools(*["t%d_x" % i for i in range(10)])
    assert len(mod.lean_filter_tools(_harness(), tools, "")) == 4


def test_nameless_tools_ignored():
    tools = [{"x": 1}, _tool("read")]
    assert _names(mod.lean_filter_tools(_harness(), tools, "")) == ["read"]


def test_errors_return_original():
    def boom(t):
        raise RuntimeError("x")
    h = _harness(name_fn=boom)
    assert mod.lean_filter_tools(h, ALL, "x") is ALL
    h = _harness()
    h._lean_tools_enabled = lambda m: (_ for _ in ()).throw(ValueError())
    assert mod.lean_filter_tools(h, ALL, "x", model="m") is ALL


def test_bad_env_returns_original(monkeypatch):
    monkeypatch.setenv("GAMA_LEAN_MAX_TOOLS", "abc")
    assert mod.lean_filter_tools(_harness(), ALL, "x") is ALL


def test_returns_list_of_original_objects():
    out = mod.lean_filter_tools(_harness(), ALL, "git")
    assert isinstance(out, list)
    assert all(any(o is t for t in ALL) for o in out)


def test_wrapper_forwarding(monkeypatch):
    import gama_harness as gh
    calls = {}

    def fake(h, tools, text="", model=None):
        calls.update(h=h, tools=tools, text=text, model=model)
        return "R"

    monkeypatch.setattr(gh, "_lean_filter_tools_core", fake)
    assert gh._lean_filter_tools([1], "t", model="m") == "R"
    assert calls["h"] is sys.modules["gama_harness"]
    assert (calls["tools"], calls["text"], calls["model"]) == ([1], "t", "m")
    gh._lean_filter_tools([2])
    assert (calls["text"], calls["model"]) == ("", None)
