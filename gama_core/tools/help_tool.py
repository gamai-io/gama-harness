"""Extracted from gama_harness (help_tool) into gama_core.tools.help_tool; live harness context resolved at call time."""


def help_tool(harness, name):
    h = harness
    _ALIAS_TOOLS = h._ALIAS_TOOLS
    _tool_canon = h._tool_canon
    _tool_index = h._tool_index
    idx = _tool_index()
    nm = str(name or "")
    try:
        nm = _ALIAS_TOOLS.get(nm, _tool_canon(nm) or nm)
    except Exception:
        pass
    fn = idx.get(nm) or idx.get(str(name or ""))
    if not fn:
        try:
            import difflib as _dl
            _close = _dl.get_close_matches(nm, list(idx.keys()), n=5, cutoff=0.45)
        except Exception:
            _close = []
        return {"ok": False, "err": "unknown tool: %s" % name, "suggestions": _close,
                "hint": "Use tool_search(query=...) or list_tools() to find the exact name."}
    return {"ok": True, "name": nm, "description": fn.get("description"), "parameters": fn.get("parameters")}

