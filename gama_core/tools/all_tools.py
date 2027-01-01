"""Extracted from gama_harness (gama_all_tools); live harness context resolved at call time."""


def all_tools(harness):
    """All tools: harness + our MCP (MCP takes precedence for identical names)."""
    h = harness
    MCP_NAMES = h.MCP_NAMES
    MCP_TOOLS = h.MCP_TOOLS
    PRODUCT_ALLOWED_TOOLS = h.PRODUCT_ALLOWED_TOOLS
    TOOLS = h.TOOLS
    _ALIAS_TOOLS = h._ALIAS_TOOLS
    _PUBLIC_BLOCKED_TOOLS = h._PUBLIC_BLOCKED_TOOLS
    _external_profile = h._external_profile
    _mcp_mgr = h._mcp_mgr
    _no_limit = h._no_limit
    _plugin_maybe_reload = h._plugin_maybe_reload
    _profile = h._profile
    _superadmin = h._superadmin
    load_mcp_tools = h.load_mcp_tools
    os = h.os
    try:
        _plugin_maybe_reload()
    except Exception:
        pass
    try:
        load_mcp_tools()
    except Exception:
        pass
    # ALL_TOOLS_LIVE_REBIND_V1: reload/load may reassign TOOLS/MCP_* globals in harness.
    TOOLS = h.TOOLS
    MCP_NAMES = h.MCP_NAMES
    MCP_TOOLS = h.MCP_TOOLS
    PRODUCT_ALLOWED_TOOLS = h.PRODUCT_ALLOWED_TOOLS
    _ALIAS_TOOLS = h._ALIAS_TOOLS
    _PUBLIC_BLOCKED_TOOLS = h._PUBLIC_BLOCKED_TOOLS
    if _external_profile():
        # DESKTOP_OPEN_V1: keep the curated product catalog AND expose user-installed plugins/MCP
        _base = [t for t in TOOLS if (((t.get("function") or {}).get("name") or "") in PRODUCT_ALLOWED_TOOLS
                                      or ((t.get("function") or {}).get("name") or "").startswith("plugin__"))]
        _have = {((t.get("function") or {}).get("name") or "") for t in _base}
        _extra = [t for t in MCP_TOOLS if ((t.get("function") or {}).get("name") or "") not in _have
                  and ((t.get("function") or {}).get("name") or "") not in _PUBLIC_BLOCKED_TOOLS]
        return _base + _extra
    _NATIVE_WINS = {"browser", "hc", "vision", "mail", "sandbox", "doc", "process", "todo_write", "summarize_paths", "chart", "office_edit", "session_recall", "structured_output", "session_send", "mcp_admin", "hc_computer_bg", "br_vault", "pptx_create", "docx_template", "email_search", "hc_mobile", "sql_write"}  # NATIVE_TOOLS_5_V1  # NATIVE_SCHEMA_WINS_V1 + NATIVE_TOOLS_2_V1 + NATIVE_TOOLS_4_V1
    _NATIVE_WINS.update(("pdf_forms", "calendar", "contacts", "rss_news", "sql_schema", "image_gen"))  # NATIVE_TOOLS_6_V1
    _NATIVE_WINS.update(("dev_run", "plan", "context_compact", "diagnostics_run"))  # NATIVE_TOOLS_7_V1
    _NATIVE_WINS.add("skill_load")  # SKILL_LOAD_V1
    _NATIVE_WINS.update(("lsp_symbols", "lsp_definition", "lsp_references", "lsp_overview", "lsp_rename"))  # LSP_TOOLS_V1
    _NATIVE_WINS.update(("lsp_hover", "lsp_servers"))  # CORE_C_V1
    _NATIVE_WINS.update(("cache_stats", "cache_clear"))  # CORE_E_V1
    _NATIVE_WINS.add("mcp_oauth")  # CORE_E_V1
    base = [t for t in TOOLS if ((t.get("function") or {}).get("name") not in MCP_NAMES)
            or ((t.get("function") or {}).get("name") in _NATIVE_WINS)]
    extra = [t for t in MCP_TOOLS if (t.get("function") or {}).get("name") not in _NATIVE_WINS]
    _HIDDEN = {"web", "sbrowse", "code",
               # NO_EXTERNAL_AGENT_V2 (2026-12-04): vanjski agenti se ne nude modelu ni u "full"
               "opencode", "opencode_free", "codex", "goose", "claude_ask", "cli_agent",
               "sister_agent", "sister", "hands",
               "fanout", "ask", "gama_ask", "persona", "crew"}
    if _profile() != "general" and not (_no_limit() or _superadmin()):
        _HIDDEN.update(("deep_research", "research"))
    if _profile() != "full" and not (_no_limit() or _superadmin()):
        base = [t for t in base if (t.get("function") or {}).get("name") not in _HIDDEN]
        extra = [t for t in extra if (t.get("function") or {}).get("name") not in _HIDDEN]
    # BRAIN_SCHEMA_V1: memory must be visible to the model (handlers existed without a schema)
    _have = {(t.get("function") or {}).get("name") for t in (base + extra)}
    for _nm, _desc, _props in (
        ("memory_search", "Pretrazi zajednicku memoriju (sve sesije/agenti).", {"query": {"type": "string"}, "k": {"type": "integer"}}),
        ("memory_write", "Upisi trajnu cinjenicu/lekciju u memoriju.", {"topic": {"type": "string"}, "fact": {"type": "string"}, "kind": {"type": "string"}}),
        ("memory_read", "ProcItaj puni zapis iz memorije po id/ref.", {"id_or_ref": {"type": "string"}}),
        ("kb", "Pretrazi bazu znanja (OpenSearch: skillovi + kod, 13.9k dokumenata).", {"query": {"type": "string"}, "k": {"type": "integer"}}),
    ):
        if _nm not in _have:
            base.append({"type": "function", "function": {"name": _nm, "description": _desc,
                         "parameters": {"type": "object", "properties": _props, "required": list(_props)[:2]}}})
    if str(os.environ.get("GAMA_EXTRA_MCP", "") or "").strip().lower() not in ("", "0", "false", "off", "no"):
        try:
            mm = _mcp_mgr()
            if mm:
                have = set((t.get("function") or {}).get("name") for t in base) | set((t.get("function") or {}).get("name") for t in extra)
                for d in mm.defs():
                    if (d.get("function") or {}).get("name") not in have:
                        extra.append(d)
        except Exception:
            pass
    try:
        _by = {}
        for _t in (base + extra):
            _f = _t.get("function") or {}
            if _f.get("name"):
                _by[_f["name"]] = _f
        _names_now = set(_by.keys())
        for _a, _tg in _ALIAS_TOOLS.items():
            if _a in _names_now:
                continue
            _src = _by.get(_tg)
            if not _src:
                continue
            base.append({"type": "function", "function": {
                "name": _a,
                "description": ("(alias za %s) " % _tg) + str(_src.get("description") or "")[:180],
                "parameters": _src.get("parameters") or {"type": "object", "properties": {}}}})
    except Exception:
        pass
    return base + extra


