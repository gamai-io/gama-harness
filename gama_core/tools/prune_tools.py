"""Extracted from gama_harness (gama_prune_tools); live harness context resolved at call time."""


def prune_tools(harness, tools, text):
    h = harness
    MCP_NAMES = h.MCP_NAMES
    MCP_TOOLS = h.MCP_TOOLS
    PRODUCT_ALLOWED_TOOLS = h.PRODUCT_ALLOWED_TOOLS
    _PRUNE_CORE = h._PRUNE_CORE
    _external_profile = h._external_profile
    _re = h._re
    if _external_profile():
        _pnames = set(PRODUCT_ALLOWED_TOOLS)
        try:
            _pnames |= set(MCP_NAMES) | {(t.get("function") or {}).get("name") for t in MCP_TOOLS}
        except Exception:
            pass
        return [t for t in (tools or []) if (((t.get("function") or {}).get("name") or "") in _pnames
                                               or ((t.get("function") or {}).get("name") or "").startswith(("plugin__", "mcp__")))]
    try:
        if "plugin" not in str(text or "").lower():
            tools = [t for t in (tools or []) if not str((t.get("function") or {}).get("name") or "").startswith("plugin__")]
    except Exception:
        pass
    """TOOL_PRUNE_V1: posalji modelu samo relevantne alate (manje lutanja), izvrsavanje ostaje neograniceno."""
    try:
        if not isinstance(tools, list) or len(tools) <= 26:
            return tools
        t = str(text or "").lower()
        want = set(_PRUNE_CORE)
        if "notion" in t:
            want |= {"notion_search", "notion_read", "notion_append", "notion_create"}
        if _re.search(r"(?i)(screenshot|displej|ekran)", t):
            want |= {"see", "verify_screen"}
        if _re.search(r"(?i)(otvori|klikni|ukucaj|word|excel|prozor)", t):
            want |= {"node_agent", "verify_screen", "hc", "see"}
        if _re.search(r"(?i)(zakaz|schedule|podsjeti)", t):
            want |= {"schedule"}
        if _re.search(r"(?i)(sql|baza|kupc|faktur|ponud|artikl|zalih|pdv)", t):
            want |= {"sql", "ponuda", "fleet_status"}
        if _re.search(r"(?i)(pdf|docx|word|excel|xlsx|dokument|tabel)", t):
            want |= {"office_edit", "pdf_read", "xlsx_read", "docx_template"}
        if _re.search(r"(?i)(code|kod|python|funkcij|refaktor|test)", t):
            want |= {"apply_patch", "git", "test_run", "repomap", "sandbox_shell"}
        if _re.search(r"(?i)(subagent|pod-?agent|podagent|delegiraj|agent_types)", t):
            want |= {"subagent", "subagent_batch", "agent_types", "subagent_status"}
        if _re.search(r"(?i)(pdf|fajl|file)", t):
            want |= {"pdf_read", "xlsx_read"}
        out = []
        for tl in tools:
            try:
                nm = ((tl or {}).get("function") or {}).get("name")
            except Exception:
                nm = None
            if nm in want:
                out.append(tl)
        if len(out) < 8:
            return tools
        return out
    except Exception:
        return tools


