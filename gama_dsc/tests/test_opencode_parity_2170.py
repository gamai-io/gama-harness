"""OpenCode tool-calling parity: defaults, prompt, fastpath guard, tool descriptions."""
import os

import gama_harness as g


def test_owner_private_default_tool_mode_is_code_public_is_lean(monkeypatch):
    monkeypatch.delenv("GAMA_TOOL_MODE_DEFAULT", raising=False)
    monkeypatch.setenv("GAMA_PROFILE", "full")
    assert g._external_profile() is False
    assert g._tool_mode_default() == "code"
    monkeypatch.setenv("GAMA_PROFILE", "external")
    assert g._external_profile() is True
    assert g._tool_mode_default() == "lean"
    monkeypatch.setenv("GAMA_TOOL_MODE_DEFAULT", "general")
    assert g._tool_mode_default() == "general"


def test_explain_fastpath_respects_fastpath_off(monkeypatch):
    def _boom(*a, **k):
        raise AssertionError("LLM must not be called when fastpath is off")
    monkeypatch.setattr(g, "llm_chat_stream", _boom)
    monkeypatch.setattr(g, "llm_chat", _boom)
    monkeypatch.setattr(g, "_fastpath_off", lambda: True)
    assert g.try_fast_explain("Zašto je nebo plavo?", sid="parity-sid") is None


def test_tool_first_prompt_and_descriptions_present(monkeypatch):
    assert "TOOL_FIRST_V1" in g.OPENCODE_TOOL_FIRST_V1
    assert "PARALLEL" in g.OPENCODE_TOOL_FIRST_V1
    assert "never give up" in g.OPENCODE_TOOL_FIRST_V1
    # owner full prompt includes the block
    monkeypatch.setenv("GAMA_PROFILE", "full")
    monkeypatch.setenv("GAMA_AGENT_FIRST", "1")
    sp = g._sys_prompt()
    assert "TOOL_FIRST_V1" in sp
    # public external prompt includes it too
    monkeypatch.setenv("GAMA_PROFILE", "external")
    sp2 = g._sys_prompt()
    assert "TOOL_FIRST_V1" in sp2
    # core tool descriptions are no longer terse one-liners; they explain when to use
    by = {((t.get("function") or {}).get("name")): (t.get("function") or {}).get("description", "")
          for t in g.TOOLS}
    for name in ("fs_read", "fs_write", "fs_edit", "fs_glob", "fs_grep", "shell", "test_run",
                 "web_search", "web_fetch", "todo_write", "plan", "apply_patch"):
        d = by.get(name, "")
        assert len(d) > 100, (name, d)
    assert "FS_TOOLS_V1: read file" not in by["fs_read"]
    assert "Read a file" in by["fs_read"]
    assert "Search file contents" in by["fs_grep"]
    assert "Find files by glob" in by["fs_glob"]
    # public tool-mode lists unchanged (30 each)
    for mode in ("general", "code"):
        assert len(g._TOOL_MODE_LISTS[mode]) == 30


def test_small_model_anti_tool_prompt_only_for_small_model():
    assert g._lean_prompt_block()  # exists for real small models
    assert g._lean_tools_enabled("openrouter/deepseek/deepseek-v4.1-flash") is False
    assert g._lean_tools_enabled("local/gama-local-9b") is True
