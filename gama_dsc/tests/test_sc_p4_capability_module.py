"""Offline characterization tests for gama_sc_p4_capability.sc_p4_capability and harness wrapper."""
import re
import types

import gama_sc_p4_capability as mod
import gama_harness as g

FACTS = {
    "generated_at": "2026-01-01",
    "tools": {"catalog": 10, "runtime_schema": 8, "handlers": 9},
    "skills": {"library": 33},
    "personas": {"count": 5},
    "savings": {"avg_schema_tokens_live": 1200, "saved_pct_live": 41.256},
    "model": {"tier_accuracy": "0.9", "tier_accuracy_pct": 90, "ece_after": 0.01234},
    "latency": {"l0_p50_ms": 7},
}


def make_harness(facts=FACTS, models=None, plugins=None, plugin_tools=None, mcp=3, **over):
    calls = {"facts": 0, "models": 0, "mcp": 0}

    def load():
        calls["facts"] += 1
        if isinstance(facts, Exception):
            raise facts
        return facts

    def lm():
        calls["models"] += 1
        if isinstance(models, Exception):
            raise models
        return models

    def mc():
        calls["mcp"] += 1
        if isinstance(mcp, Exception):
            raise mcp
        return mcp

    ns = dict(
        PLUGINS={} if plugins is None else plugins,
        PLUGIN_TOOLS={} if plugin_tools is None else plugin_tools,
        _SC_P4_RE=re.compile(r"(?i)\b(?:koliko|capab\w*)\b"),
        _mcp_cfg_count=mc, _re=re, _sc_load_facts=load, list_models=lm)
    ns.update(over)
    h = types.SimpleNamespace(**ns)
    h.calls = calls
    return h


def run(t, raw=None, **kw):
    h = make_harness(**kw)
    return mod.sc_p4_capability(h, t, raw=raw), h


def test_negative_gate_no_tools_raw_and_t():
    r, h = run("koliko alata", raw="bez alata molim")
    assert r is None and h.calls["facts"] == 0
    r, _ = run("koliko alata no tools")
    assert r is None
    r, _ = run("koliko alata NO TOOL")
    assert r is None
    r, _ = run("koliko bez alat")
    assert r is None


def test_raw_overrides_t_when_truthy():
    # raw has no negation -> t's negation is ignored
    r, _ = run("koliko alata bez alata", raw="koliko alata")
    assert r is not None


def test_regex_nonmatch_returns_none_without_loading_facts():
    r, h = run("zdravo svijete")
    assert r is None and h.calls["facts"] == 0


def test_facts_not_dict_returns_none():
    for f in (None, [], "x", 3):
        r, _ = run("koliko alata", facts=f)
        assert r is None


def test_facts_exception_propagates():
    import pytest
    with pytest.raises(RuntimeError):
        run("koliko alata", facts=RuntimeError("x"))


def test_no_parts_returns_none():
    r, _ = run("koliko toga")
    assert r is None


def test_tools_part_and_result_shape():
    r, h = run("koliko alata")
    assert r == {
        "say": "Prema FACTS.json (2026-01-01): alata 10 u katalogu (8 runtime šema, 9 handlera).",
        "facts": FACTS, "source": "config/FACTS.json"}
    assert h.calls["mcp"] == 0 and h.calls["models"] == 0


def test_plugin_counts_live_dicts():
    r, _ = run("koliko plugin", plugins={"a": 1, "b": 2}, plugin_tools={"x": 1})
    assert "pluginova 2 (1 alata)" in r["say"]
    assert "MCP" not in r["say"]


def test_plugin_counts_disabled_none_and_malformed():
    # None dicts -> len() raises -> part silently skipped
    r, _ = run("koliko plugin", plugins=None)
    assert r is not None
    h = make_harness()
    h.PLUGINS = None
    out = mod.sc_p4_capability(h, "koliko plugin")
    assert "pluginova" not in out["say"] and "alata 10" in out["say"]
    h.PLUGINS = {"a": {"disabled": True}}
    h.PLUGIN_TOOLS = 5  # malformed
    out = mod.sc_p4_capability(h, "koliko plugin")
    assert "pluginova" not in out["say"]
    h.PLUGIN_TOOLS = {}
    out = mod.sc_p4_capability(h, "koliko plugin")
    assert "pluginova 1 (0 alata)" in out["say"]


def test_mcp_count_and_failure():
    r, h = run("koliko mcp", mcp=4)
    assert "MCP servera 4" in r["say"] and "pluginova" not in r["say"]
    r, _ = run("koliko mcp", mcp=OSError("no"))
    assert "MCP" not in r["say"] and "alata 10" in r["say"]


def test_mcp_only_with_tool_word_branch():
    # "mcp" matches the tool regex itself
    r, _ = run("capability mcp plugin", plugins={"a": 1}, plugin_tools={})
    assert "pluginova 1 (0 alata)" in r["say"] and "MCP servera 3" in r["say"]


def test_tool_word_requires_word_boundary():
    r, _ = run("capability toolset")
    assert r is None


def test_skills_part():
    r, _ = run("koliko skillova")
    assert r["say"] == "Prema FACTS.json (2026-01-01): skillova 33."
    r, _ = run("koliko skill", facts={"skills": None, "generated_at": None})
    assert r["say"] == "Prema FACTS.json (?): skillova None."


def test_models_success():
    r, h = run("koliko modela", models={"count": 7})
    assert "modela 7" in r["say"]
    assert "tier accuracy 0.9 (90%), ECE 0.0123" in r["say"]
    assert h.calls["models"] == 1


def test_models_failure_variants():
    for m in (RuntimeError("x"), None, {}, {"count": "abc"}, {"count": 0}):
        r, _ = run("koliko model", models=m)
        assert "modela" not in r["say"]
        assert "tier accuracy" in r["say"]


def test_models_without_model_facts_and_no_count_gives_none():
    r, _ = run("koliko model", models={"count": 0}, facts={"tools": {}})
    assert r is None
    r, _ = run("koliko model", models={"count": 2}, facts={"model": {}})
    assert r["say"] == "Prema FACTS.json (?): modela 2."


def test_model_ece_none_defaults_zero():
    r, _ = run("koliko model", models=None,
               facts={"model": {"tier_accuracy": 1, "tier_accuracy_pct": 100, "ece_after": None}})
    assert "ECE 0.0000" in r["say"]


def test_persona_part():
    for w in ("persona", "agent", "agente", "agenata"):
        r, _ = run("koliko " + w)
        assert "persona/agent profila 5" in r["say"]


def test_benchmark_part():
    r, _ = run("capability benchmark")
    assert "live šema 1200 tokena (41.26% ušteda)" in r["say"]
    assert "L0 p50 7 ms" in r["say"]
    r, _ = run("capability performanse", facts={"savings": {}, "latency": {}})
    assert r is None
    r, _ = run("capability benchmark",
               facts={"savings": {"avg_schema_tokens_live": 5, "saved_pct_live": None}})
    assert "(0.00% ušteda)" in r["say"]


def test_parts_joined_in_order():
    r, _ = run("koliko alata skill model persona benchmark", models={"count": 2})
    s = r["say"]
    order = [s.index(k) for k in ("alata 10", "skillova", "modela 2", "persona/agent", "live šema", "L0 p50")]
    assert order == sorted(order) and "; " in s and s.endswith(".")


def test_default_raw_none_uses_t():
    h = make_harness()
    assert mod.sc_p4_capability(h, "koliko alata bez alata") is None
    assert mod.sc_p4_capability(h, "koliko alata", raw="") is not None


def test_wrapper_default_raw_and_forwarding(monkeypatch):
    seen = []

    def fake(harness, t, raw=None):
        seen.append((harness, t, raw))
        return "sentinel"

    monkeypatch.setattr(g, "_sc_p4_capability_core", fake)
    import sys
    assert g._sc_p4_capability("abc") == "sentinel"
    assert seen[-1] == (sys.modules[g.__name__], "abc", None)
    assert g._sc_p4_capability("abc", raw="RAW") == "sentinel"
    assert seen[-1][2] == "RAW"
    g._sc_p4_capability("q", "r")
    assert seen[-1][1:] == ("q", "r")


def test_wrapper_runs_module_against_live_harness(monkeypatch):
    monkeypatch.setattr(g, "_sc_load_facts", lambda: dict(FACTS))
    monkeypatch.setattr(g, "list_models", lambda: {"count": 1})
    r = g._sc_p4_capability("capability skillova", raw="bez alata")
    assert r is None
