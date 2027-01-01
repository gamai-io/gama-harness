"""Extracted from gama_harness (_code_toolset) into gama_core.agent.code_toolset; live harness context resolved at call time."""


def _code_toolset(harness, tools):
    """CODE_TOOLSET_V1: for code tasks don't send plugin__*/code_mode/business/GUI tools (less wandering).

    CODE_TOOLSET_SINGLE_SOURCE_V1 (2026-12-06, proof: the log showed TWO cuts in the same call
    -- `TOOLS_CODE_V1: 11 (of 25)` then `CODE_TOOLSET_V1: 28 -> 10` -- two lists (_TOOLS_CODE and
    _CODE_TOOL_KEEP) that diverge. The model was getting 10-11 tools; in the whole log 177 fs_read
    vs 1 fs_write. Now: ONE union of both lists, and the write/edit tool is NEVER dropped.
    """
    h = harness
    _CODE_TOOL_KEEP = h._CODE_TOOL_KEEP
    _PM_WRITE_TOOLS = h._PM_WRITE_TOOLS
    _TOOLS_CODE = h._TOOLS_CODE
    try:
        _keep = set(_TOOLS_CODE) | set(_CODE_TOOL_KEEP) | set(_PM_WRITE_TOOLS)
        out = []
        for t in (tools or []):
            n = str((t.get("function") or {}).get("name") or "")
            if not n:
                continue
            if n in _keep or n.startswith(("fs_", "lsp_", "git")):
                out.append(t)
        if len(out) < 8:
            return tools
        _have = set((t.get("function") or {}).get("name") for t in out)
        for t in (tools or []):
            n = str((t.get("function") or {}).get("name") or "")
            if n in _PM_WRITE_TOOLS and n not in _have:
                out.append(t)
        return out
    except Exception:
        return tools

