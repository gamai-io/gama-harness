"""Batch 193 offline tests: deferred MCP/plugin prompt-tail stubs + P2 loadable catalog."""
import types
from pathlib import Path

import pytest

from gama_core.agent import deferred_tool_stubs as ds


def _tool(name, desc=""):
    return {"type": "function", "function": {"name": name, "description": desc,
                                             "parameters": {"type": "object", "properties": {}}}}


def _h(**kw):
    base = dict(
        MCP_NAMES={"mcp__srv__search", "native_mcp"},
        PLUGIN_TOOLS={"plugin__demo": {}},
        PRODUCT_ALLOWED_TOOLS={"fs_read", "plugin__demo", "mcp__srv__search"},
        _PUBLIC_BLOCKED_TOOLS={"mcp__srv__blocked"},
        _external_profile=lambda: False,
        _toolset_allowed=lambda n: n != "mcp__srv__denied",
    )
    base.update(kw)
    return types.SimpleNamespace(**base)


def test_deferred_stub_entries_filters_sorts_and_caps(monkeypatch):
    cat = [
        _tool("fs_read", "core"),
        _tool("plugin__zeta", "Plugin Z\nline\x07two " + "x" * 200),
        _tool("mcp__srv__search", "MCP search"),
        _tool("mcp__srv__blocked", "blocked"),
        _tool("mcp__srv__denied", "denied"),
        _tool("native_mcp", "by name"),
        _tool("plugin__active", "already loaded"),
    ]
    entries, omitted = ds.deferred_stub_entries(_h(), cat, {"fs_read", "tool_search", "plugin__active"})
    names = [n for n, _d in entries]
    assert names == ["mcp__srv__search", "native_mcp", "plugin__zeta"]
    assert omitted == 0
    monkeypatch.setenv("GAMA_DEFERRED_STUB_MAX", "2")
    entries2, omitted2 = ds.deferred_stub_entries(_h(), cat, {"fs_read", "tool_search", "plugin__active"})
    assert [n for n, _ in entries2] == ["mcp__srv__search", "native_mcp"] and omitted2 == 1
    monkeypatch.delenv("GAMA_DEFERRED_STUB_MAX", raising=False)
    # external profile hides blocked/not-product entries and keeps plugin/mcp names
    hx = _h(_external_profile=lambda: True, PRODUCT_ALLOWED_TOOLS={"fs_read", "plugin__demo"})
    cat2 = cat + [_tool("mcp__srv__other", "other"), _tool("plugin__demo", "demo")]
    ex, _ = ds.deferred_stub_entries(hx, cat2, {"fs_read", "tool_search"})
    assert [n for n, _ in ex] == ["mcp__srv__other", "mcp__srv__search", "native_mcp", "plugin__active", "plugin__demo", "plugin__zeta"]


def test_build_stub_text_caps_and_sanitizes(monkeypatch):
    assert ds.build_stub_text([]) == ""
    monkeypatch.setenv("GAMA_DEFERRED_STUB_DESC", "20")
    txt = ds.build_stub_text([("plugin__x", "line1\nline2\x00 " + "z" * 50)], omitted=3)
    assert txt.startswith(ds.STUB_MARKER)
    assert "plugin__x: line1 line2" in txt
    assert "3 more deferred" in txt
    assert "\x00" not in txt
    assert "z" * 20 not in txt
    monkeypatch.setenv("GAMA_DEFERRED_STUB_CHARS", "200")
    long_txt = ds.build_stub_text([("plugin__x", "d")] * 30)
    assert len(long_txt) <= 200


def test_inject_stub_messages_single_tail_and_prefix_stable():
    import gama_prompt_prefix as pp
    sys0 = {"role": "system", "content": "BASE PROMPT"}
    msgs = [sys0, {"role": "user", "content": "hi"}]
    fp0 = pp.prefix_fingerprint(msgs)
    t1 = ds.build_stub_text([("plugin__a", "A")])
    out1 = ds.inject_stub_messages(msgs, t1)
    assert out1 is not msgs and len(out1) == 3 and out1[0] == sys0
    assert out1[-1] == {"role": "system", "content": t1}
    assert pp.prefix_fingerprint(out1) == fp0
    # unchanged when same tail is already at the end
    assert ds.inject_stub_messages(out1, t1) is out1
    # update replaces in place (no duplicate), still one trailing marker
    t2 = ds.build_stub_text([("plugin__b", "B")])
    out2 = ds.inject_stub_messages(out1, t2)
    assert [m.get("content") for m in out2 if str(m.get("content", "")).startswith(ds.STUB_MARKER)] == [t2]
    assert out2[-1]["content"] == t2 and out2[0] == sys0
    # empty removes stale marker
    out3 = ds.inject_stub_messages(out2, "")
    assert len(out3) == 2 and all(not str(m.get("content", "")).startswith(ds.STUB_MARKER) for m in out3)
    # duplicate stale markers collapse to one
    dups = out1[:-1] + [{"role": "system", "content": ds.build_stub_text([("plugin__old", "o")])}, out1[-1]]
    outd = ds.inject_stub_messages(dups, t2)
    assert sum(1 for m in outd if str(m.get("content", "")).startswith(ds.STUB_MARKER)) == 1


def test_apply_deferred_stubs_requires_loader_and_is_env_gated(monkeypatch):
    h = _h()
    sys0 = {"role": "system", "content": "BASE"}
    msgs = [sys0, {"role": "user", "content": "q"}]
    cat = [_tool("tool_search"), _tool("plugin__a", "A"), _tool("mcp__srv__search", "S")]
    out = ds.apply_deferred_stubs(h, msgs, cat, [_tool("tool_search")])
    assert len(out) == 3 and "plugin__a" in out[-1]["content"] and "mcp__srv__search" in out[-1]["content"]
    # if no loader is active, no tail is advertised (and stale marker removed)
    out2 = ds.apply_deferred_stubs(h, out, cat, [_tool("fs_read")])
    assert len(out2) == 2
    # active plugin tool is not advertised again
    out3 = ds.apply_deferred_stubs(h, msgs, cat, [_tool("tool_search"), _tool("plugin__a")])
    assert "plugin__a" not in out3[-1]["content"] and "mcp__srv__search" in out3[-1]["content"]
    # env kill switch leaves messages untouched
    monkeypatch.setenv("GAMA_DEFERRED_MCP_STUBS", "0")
    assert ds.apply_deferred_stubs(h, msgs, cat, [_tool("tool_search")]) is msgs
    # malformed input never raises
    assert ds.apply_deferred_stubs(h, None, cat, [_tool("tool_search")]) is None


def test_deferred_mcp_catalog_for_p2(monkeypatch):
    h = _h()
    raw = [
        _tool("fs_read", "core"),
        _tool("plugin__b", "B"),
        _tool("mcp__srv__search", "S"),
        _tool("mcp__srv__blocked", "blocked"),
        _tool("mcp__srv__denied", "denied"),
        _tool("plugin__bad", "x"),
    ]
    h._toolset_allowed = lambda n: n not in ("mcp__srv__denied", "plugin__bad")
    existing = {"fs_read"}
    cat = ds.deferred_mcp_catalog(h, raw, existing_names=existing, max_names=10)
    assert [n for n, _ in cat] == ["mcp__srv__search", "plugin__b"]
    assert ds.deferred_mcp_catalog(h, raw, existing_names=existing, max_names=0) == []
    assert len(ds.deferred_mcp_catalog(h, raw, existing_names=existing, max_names=1)) == 1
    hx = _h(_external_profile=lambda: True, PRODUCT_ALLOWED_TOOLS={"fs_read", "plugin__b"})
    hx._toolset_allowed = lambda n: n not in ("mcp__srv__denied", "plugin__bad")
    catx = ds.deferred_mcp_catalog(hx, raw, existing_names=existing, max_names=10)
    assert [n for n, _ in catx] == ["mcp__srv__search", "plugin__b"]


def test_p2_wiring_markers_present():
    p = Path(__file__).resolve().parents[2] / "gama_core" / "agent" / "agent_p2.py"
    src = p.read_text(encoding="utf-8")
    assert "P2_DEFERRED_MCP_V1" in src and "_dmcp(" in src
    assert "P2_DEFERRED_STUB_TAIL_V1" in src and "_apply_dstubs_p2(" in src
    src2 = (Path(__file__).resolve().parents[2] / "gama_core" / "agent" / "run_agent_core.py").read_text(encoding="utf-8")
    assert "DEFERRED_STUB_TAIL_V1" in src2 and "_apply_dstubs(" in src2


def test_stub_default_omits_descriptions_and_skips_unsafe_names(monkeypatch):
    monkeypatch.delenv("GAMA_DEFERRED_STUB_DESC", raising=False)
    monkeypatch.delenv("GAMA_DEFERRED_STUB_CHARS", raising=False)
    txt = ds.build_stub_text([("plugin__safe", "SECRET_PROMPT_INJECTION")])
    assert "plugin__safe" in txt and "SECRET_PROMPT_INJECTION" not in txt
    cat = [_tool("plugin__bad\nname", "x"), _tool("plugin__ok", "x"), _tool("x" * 200, "y")]
    entries, _ = ds.deferred_stub_entries(_h(), cat, {"tool_search"})
    assert [n for n, _ in entries] == ["plugin__ok"]


def test_apply_deferred_stubs_respects_tool_mode_gate(monkeypatch):
    h = _h()
    h._tool_mode_current = lambda model=None: "code"
    h._TOOL_MODE_LISTS = {"code": ("fs_read",)}
    msgs = [{"role": "system", "content": "BASE"}, {"role": "user", "content": "q"}]
    cat = [_tool("tool_search"), _tool("plugin__a", "A")]
    out = ds.apply_deferred_stubs(h, msgs, cat, [_tool("tool_search")])
    assert out == msgs
