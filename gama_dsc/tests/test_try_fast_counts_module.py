"""Offline characterization tests for gama_try_fast_counts.try_fast_counts and the harness wrapper."""
import json
import os
import re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_try_fast_counts import try_fast_counts  # noqa: E402


class FakeMgr:
    def __init__(self, st):
        self._st = st

    def status(self):
        return self._st


def _raise(exc):
    raise exc


def make_h(tools=("a", "b", "c"), mcp_tools=("m1", "m2"), plugins=("p1",), plugin_tools=("pt1", "pt2"),
           mgr=None, workdir="/nonexistent-wd", brain=None):
    calls = {"brain": 0}

    def brain_map():
        calls["brain"] += 1
        return brain

    h = types.SimpleNamespace(
        MCP_TOOLS=list(mcp_tools),
        PLUGINS=dict((p, {}) for p in plugins),
        PLUGIN_TOOLS=list(plugin_tools),
        TOOLS=dict((t, {}) for t in tools),
        WORKDIR=workdir,
        _MCPM=[mgr],
        _folda=lambda s: s,
        _mcp_is_mgr=lambda m: isinstance(m, FakeMgr),
        _re=re,
        brain_map=brain_map,
        json=json,
        os=os,
    )
    h.calls = calls
    return h


def MGR():
    return FakeMgr({"x": {"alive": True}, "y": {"alive": False}, "z": {"alive": True}, "w": None})


def trj(tool):
    return [{"tool": tool, "args": {}, "ok": True}]


# ---------- tools ----------

def test_count_tools_full():
    r = try_fast_counts(make_h(mgr=MGR()), "Koliko alata imas?")
    assert r == {
        "ok": True, "steps": 1, "fastpath": "count_tools", "engine": "health",
        "say": "Imam **5** alata (iz /health: 3 native + 2 MCP); MCP servera 4, zivih 2. Pluginova 1 (2 alata).",
        "trajectory": trj("health"),
    }


@pytest.mark.parametrize("q", ["koliko tools ima", "koliko toolova", "koliko tool", "koliko alat"])
def test_count_tools_variants(q):
    assert try_fast_counts(make_h(mgr=MGR()), q)["fastpath"] == "count_tools"


def test_count_tools_no_manager():
    r = try_fast_counts(make_h(mgr=None), "koliko alata")
    assert "MCP servera 0, zivih 0." in r["say"]


def test_count_tools_status_none_and_raises():
    r = try_fast_counts(make_h(mgr=FakeMgr(None)), "koliko alata")
    assert "MCP servera 0, zivih 0." in r["say"]

    class Boom(FakeMgr):
        def status(self):
            raise RuntimeError("x")

    h = make_h(mgr=Boom({}))
    h._mcp_is_mgr = lambda m: True
    assert "MCP servera 0, zivih 0." in try_fast_counts(h, "koliko alata")["say"]


def test_count_tools_plugin_error_omits_suffix():
    h = make_h(mgr=MGR())
    h.PLUGINS = None
    r = try_fast_counts(h, "koliko alata")
    assert r["fastpath"] == "count_tools"
    assert "Pluginova" not in r["say"]


def test_live_lists_are_read_at_call_time():
    h = make_h(mgr=MGR())
    assert "**5**" in try_fast_counts(h, "koliko alata")["say"]
    h.MCP_TOOLS.append("m3")
    h.TOOLS["d"] = {}
    assert "**7**" in try_fast_counts(h, "koliko alata")["say"]


def test_tools_take_precedence_over_mcp_and_plugins():
    assert try_fast_counts(make_h(mgr=MGR()), "koliko alata ima mcp plugin")["fastpath"] == "count_tools"


# ---------- mcp ----------

def test_count_mcp():
    r = try_fast_counts(make_h(mgr=MGR()), "koliko mcp servera")
    assert r == {"ok": True, "steps": 1, "fastpath": "count_mcp", "engine": "health",
                 "say": "MCP servera: **4**, zivih: **2/4**.", "trajectory": trj("health")}


@pytest.mark.parametrize("q", ["koliko servera", "koliko server ima", "koliko mcp"])
def test_count_mcp_variants(q):
    assert try_fast_counts(make_h(mgr=MGR()), q)["fastpath"] == "count_mcp"


def test_count_mcp_no_manager():
    assert try_fast_counts(make_h(mgr=None), "koliko mcp servera")["say"] == "MCP servera: **0**, zivih: **0/0**."


@pytest.mark.parametrize("res", ["ram", "memorije", "cpu", "procesor", "disk", "swap", "gpu", "vram"])
def test_mcp_hardware_exclusion(res):
    assert try_fast_counts(make_h(mgr=MGR()), "koliko servera %s" % res) is None


# ---------- plugins ----------

def test_count_plugins():
    r = try_fast_counts(make_h(), "koliko pluginova ima")
    assert r == {"ok": True, "steps": 1, "fastpath": "count_plugins", "engine": "health",
                 "say": "Plugins: **1** (2 tools).", "trajectory": trj("health")}


def test_count_plugins_error_defaults_zero():
    h = make_h()
    h.PLUGINS = None
    assert try_fast_counts(h, "koliko plugin")["say"] == "Plugins: **0** (0 tools)."


# ---------- sisters / brain_map / json ----------

def test_sisters_basic():
    h = make_h(brain={"sisters": {"alfa": True, "beta": False, "gama": 1}})
    r = try_fast_counts(h, "koje sestre imas")
    assert r == {"ok": True, "steps": 1, "fastpath": "count_sisters", "engine": "status",
                 "say": "Sestre (iz /status): **2** — alfa, gama.", "trajectory": trj("status")}
    assert h.calls["brain"] == 1


@pytest.mark.parametrize("brain", [None, {}, {"sisters": None}, {"sisters": {"a": False}}])
def test_sisters_none(brain):
    r = try_fast_counts(make_h(brain=brain), "lista sisters")
    assert r["say"] == "Sestre (iz /status): **0** — nijedna."


@pytest.mark.parametrize("q", ["koliko sestre", "koliko ima sisters", "listu sestre", "najbrza sestra"])
def test_sisters_triggers(q):
    assert try_fast_counts(make_h(brain={"sisters": {"a": 1}}), q)["fastpath"] == "count_sisters"


def test_sisters_fastest_from_json(tmp_path):
    (tmp_path / "sisters_health.json").write_text(json.dumps({
        "ts": "T1",
        "results": [{"name": "slow", "ok": True, "ms": 90}, {"name": "fast", "ok": True, "ms": 12},
                    {"name": "dead", "ok": False, "ms": 1}, {"name": "nomS", "ok": True, "ms": None}, "junk"]}))
    h = make_h(brain={"sisters": {"fast": 1}}, workdir=str(tmp_path))
    r = try_fast_counts(h, "koja je najbrza sestra")
    assert r["fastpath"] == "count_sisters"
    assert r["say"].endswith("Najbrza po mjerenju (sisters_health.json): **fast** (12 ms, T1).")


def test_sisters_fastest_no_ok_results(tmp_path):
    (tmp_path / "sisters_health.json").write_text(json.dumps({"results": [{"name": "a", "ok": False, "ms": 1}]}))
    r = try_fast_counts(make_h(brain={}, workdir=str(tmp_path)), "najbrza sestra")
    assert r["say"].endswith(" Nema mjerenja u sisters_health.json.")


def test_sisters_fastest_json_null(tmp_path):
    (tmp_path / "sisters_health.json").write_text("null")
    r = try_fast_counts(make_h(brain={}, workdir=str(tmp_path)), "najbrza sestra")
    assert r["say"].endswith(" Nema mjerenja u sisters_health.json.")


def test_sisters_fastest_missing_or_bad_json(tmp_path):
    r = try_fast_counts(make_h(brain={}, workdir=str(tmp_path)), "najbrza sestra")
    assert r["say"].endswith(" Nema sisters_health.json (nema mjerenja).")
    (tmp_path / "sisters_health.json").write_text("{not json")
    r = try_fast_counts(make_h(brain={}, workdir=str(tmp_path)), "najbrza sestra")
    assert r["say"].endswith(" Nema sisters_health.json (nema mjerenja).")


def test_sisters_no_json_read_without_najbrz(tmp_path):
    (tmp_path / "sisters_health.json").write_text(json.dumps({"results": [{"name": "a", "ok": True, "ms": 1}]}))
    r = try_fast_counts(make_h(brain={}, workdir=str(tmp_path)), "koje sestre")
    assert "sisters_health" not in r["say"]


def test_sisters_brain_map_error_returns_none():
    h = make_h()
    h.brain_map = lambda: _raise(RuntimeError("x"))
    assert try_fast_counts(h, "koje sestre") is None


# ---------- negative / env / locale ----------

@pytest.mark.parametrize("q", [
    "", None, "zdravo", "koliko je sati", "how many tools do you have", "alata", "koliko",
    "koliko alata? a koliko servera?",
    "koliko alata bez alata", "koliko alata no tools", "koliko tool u fajl x",
    "koliko alata u folder", "koliko alata u /tmp/x", "koliko alata u workspace/x",
    "koliko alata u /opt/y", "koliko alata a.py", "koliko alata b.js", "koliko alata c.md",
    "koliko alata direktorij", "koliko alata file", "koliko " + "x" * 140 + " alata",
])
def test_negative_cases(q):
    h = make_h(mgr=MGR(), brain={"sisters": {"a": 1}})
    assert try_fast_counts(h, q) is None


def test_length_boundary_140():
    base = "koliko alata "
    ok = base + "x" * (140 - len(base))
    assert len(ok) == 140
    assert try_fast_counts(make_h(), ok)["fastpath"] == "count_tools"
    assert try_fast_counts(make_h(), ok + "x") is None


def test_single_question_mark_allowed():
    assert try_fast_counts(make_h(), "koliko alata?")["fastpath"] == "count_tools"


def test_uses_folda_and_lowercases_first():
    seen = []
    h = make_h()
    h._folda = lambda s: seen.append(s) or s
    assert try_fast_counts(h, "KOLIKO ALATA")["fastpath"] == "count_tools"
    assert seen == ["koliko alata"]
    assert try_fast_counts(h, "Koliko Pluginova")["fastpath"] == "count_plugins"


def test_folda_raising_returns_none():
    h = make_h()
    h._folda = lambda s: _raise(ValueError("x"))
    assert try_fast_counts(h, "koliko alata") is None


def test_missing_preamble_dependency_raises():
    h = make_h()
    del h.MCP_TOOLS
    with pytest.raises(AttributeError):
        try_fast_counts(h, "koliko alata")  # attribute preamble is outside the try


def test_no_logging_or_side_effects():
    h = make_h(mgr=MGR())
    h.log = lambda *a, **k: pytest.fail("module must not log")
    try_fast_counts(h, "koliko alata")
    try_fast_counts(h, "koliko servera")
    assert h.MCP_TOOLS == ["m1", "m2"]


# ---------- wrapper ----------

def test_wrapper_source_delegates():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    assert "from gama_try_fast_counts import try_fast_counts as try_fast_counts_core" in src
    if ("def try_fast_counts(text):\n"
            "    return try_fast_counts_core(sys.modules[__name__], text)") not in src:
        pytest.skip("harness wrapper overridden by external profile")


def test_wrapper_forwarding_behaviour():
    mod = types.ModuleType("fake_harness_counts")
    mod.__dict__.update(vars(make_h(mgr=MGR())))
    mod.sys = sys
    mod.try_fast_counts_core = try_fast_counts
    exec("def try_fast_counts(text):\n    return try_fast_counts_core(sys.modules[__name__], text)\n",
         mod.__dict__)
    sys.modules[mod.__name__] = mod
    try:
        assert mod.try_fast_counts("koliko mcp servera")["fastpath"] == "count_mcp"
        mod.PLUGIN_TOOLS.append("pt3")
        assert mod.try_fast_counts("koliko pluginova")["say"] == "Plugins: **1** (3 tools)."
        assert mod.try_fast_counts("zdravo") is None
    finally:
        sys.modules.pop(mod.__name__, None)
