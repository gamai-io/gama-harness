# -*- coding: utf-8 -*-
"""Characterization tests for extracted gama_prompt_base.sys_prompt_base wrapper."""
import gama_harness as g
import gama_prompt_base as pb


def _base(monkeypatch):
    monkeypatch.setattr(g, "_external_profile", lambda: False)
    monkeypatch.setattr(g, "_profile", lambda: "general")
    monkeypatch.setattr(g, "_cur_user", lambda: "")
    monkeypatch.setattr(g, "_system_knowledge_bridge", lambda: "KB")
    monkeypatch.setattr(g, "_code_like", lambda t: False)
    monkeypatch.setattr(g, "_intent_allows", lambda *a, **k: False)
    monkeypatch.setattr(g, "_business_signal", lambda t: False)
    monkeypatch.setattr(g, "_intent_tool_hint", lambda t: "")
    monkeypatch.setattr(g, "_project_rules_for", lambda *a, **k: ("", ""))
    monkeypatch.setattr(g, "_rules_block", lambda: "")
    monkeypatch.setattr(g, "_skills_hint", lambda t: "")
    monkeypatch.setattr(g, "_stable_sys_code", lambda s: s)
    monkeypatch.setattr(g, "log", lambda *a, **k: None)
    class _FakeCV:
        def __init__(self, val=False):
            self.val = val
        def get(self, *a):
            return self.val
    monkeypatch.setattr(g, "_SMALL_MODEL_V", _FakeCV(False))
    monkeypatch.delenv("GAMA_SMALL_MODEL_MODE", raising=False)
    try:
        import gama_turnplan as _tp
        monkeypatch.setattr(_tp, "classify", lambda t: "general")
        monkeypatch.setattr(_tp, "directive", lambda c: "")
    except Exception:
        pass


def test_wrapper_delegates_to_module(monkeypatch):
    _base(monkeypatch)
    seen = {}
    def fake_core(harness):
        seen["h"] = harness
        return "X"
    monkeypatch.setattr(g, "_sys_prompt_base_core", fake_core)
    assert g._sys_prompt_base() == "X" and seen["h"] is g


def test_external_profile_rules_and_memory(monkeypatch, tmp_path):
    _base(monkeypatch)
    monkeypatch.setattr(g, "_external_profile", lambda: True)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(g, "_cwd_effective", lambda: str(tmp_path))
    monkeypatch.setattr(g, "_project_rules_for", lambda *a, **k: ("AGENTS.md", "PROJ_RULE_X"))
    monkeypatch.setattr(g, "PRODUCT_SYSTEM_PROMPT", "PRODUCT_BASE")
    (tmp_path / ".gama").mkdir()
    (tmp_path / ".gama" / "MEMORY.md").write_text("MEM_X", encoding="utf-8")
    out = g._sys_prompt_base()
    assert out.startswith("PRODUCT_BASE") and "PROJ_RULE_X" in out and "MEM_X" in out
    assert "Environment: cwd=" in out


def test_small_model_branch(monkeypatch):
    _base(monkeypatch)
    class _TrueCV:
        def get(self, *a):
            return True
    monkeypatch.setattr(g, "_SMALL_MODEL_V", _TrueCV())
    monkeypatch.setenv("GAMA_SMALL_MODEL_MODE", "1")
    monkeypatch.setattr(g, "SMALL_SYS_PROMPT", "SMALL_PROMPT")
    assert g._sys_prompt_base() == "SMALL_PROMPT"


def test_business_branch(monkeypatch):
    _base(monkeypatch)
    monkeypatch.setattr(g, "_profile", lambda: "business")
    monkeypatch.setattr(g, "_cur_user", lambda: "kupac X")
    monkeypatch.setattr(g, "_business_signal", lambda t: True)
    monkeypatch.setattr(g, "_intent_tool_hint", lambda t: "TOOL_HINT")
    monkeypatch.setattr(g, "SYSTEM_PROMPT", "SYS_BASE")
    out = g._sys_prompt_base()
    assert out.startswith("SYS_BASE") and "KB" in out and "TOOL_HINT" in out


def test_full_branch_general_and_business(monkeypatch):
    _base(monkeypatch)
    monkeypatch.setattr(g, "_profile", lambda: "full")
    monkeypatch.setattr(g, "GENERAL_PROFILE_PROMPT", "GEN_BASE")
    monkeypatch.setattr(g, "SYSTEM_PROMPT", "SYS_BASE")
    monkeypatch.setattr(g, "FACT_RULES_V1", "FACT")
    monkeypatch.setattr(g, "GUI_RULE_V1", "GUI")
    monkeypatch.setattr(g, "PROSE_RULE_V1", "PROSE")
    monkeypatch.setattr(g, "LONG_TEXT_RULE_V1", "LONG")
    monkeypatch.setattr(g, "_rules_block", lambda: "RULES_BLK")
    monkeypatch.setattr(g, "_skills_hint", lambda t: "SKILL_HINT")
    monkeypatch.setattr(g, "_intent_tool_hint", lambda t: "TOOL_HINT")
    out = g._sys_prompt_base()
    assert out.startswith("GEN_BASE") and all(x in out for x in ("FACT", "PROSE", "LONG", "RULES_BLK", "SKILL_HINT", "TOOL_HINT"))
    monkeypatch.setattr(g, "_business_signal", lambda t: True)
    out2 = g._sys_prompt_base()
    assert out2.startswith("SYS_BASE")


def test_code_branch(monkeypatch):
    _base(monkeypatch)
    monkeypatch.setattr(g, "_profile", lambda: "code")
    monkeypatch.setattr(g, "_cur_user", lambda: "fix bug")
    monkeypatch.setattr(g, "_code_like", lambda t: True)
    monkeypatch.setattr(g, "_intent_allows", lambda *a, **k: True)
    monkeypatch.setattr(g, "CODE_PROFILE_PROMPT", "CODE_BASE")
    monkeypatch.setattr(g, "_stable_sys_code", lambda s: "ST:" + s)
    monkeypatch.setattr(g, "_rules_block", lambda: "RULES_BLK")
    monkeypatch.setattr(g, "_project_rules_for", lambda *a, **k: ("AGENTS", "PROJ_R"))
    out = g._sys_prompt_base()
    assert out.startswith("ST:CODE_BASE") and "WRITE_BEFORE_CLAIM_V1" in out
    assert "NEVER delegate" in out and "RULES_BLK" in out and "PROJ_R" in out


def test_general_branch_project_rules_and_hint(monkeypatch):
    _base(monkeypatch)
    monkeypatch.setattr(g, "GENERAL_PROFILE_PROMPT", "GEN_BASE")
    monkeypatch.setattr(g, "_project_rules_for", lambda *a, **k: ("AGENTS", "PROJ_R"))
    monkeypatch.setattr(g, "_intent_tool_hint", lambda t: "TOOL_HINT")
    out = g._sys_prompt_base()
    assert out.startswith("GEN_BASE") and "PROJ_R" in out and "TOOL_HINT" in out


def test_real_harness_monkeypatch_prompt_constant_seam(monkeypatch):
    _base(monkeypatch)
    monkeypatch.setattr(g, "_profile", lambda: "general")
    monkeypatch.setattr(g, "GENERAL_PROFILE_PROMPT", "LIVE_PROMPT_XYZ")
    out = g._sys_prompt_base()
    assert "LIVE_PROMPT_XYZ" in out
    assert pb.sys_prompt_base is g._sys_prompt_base_core
