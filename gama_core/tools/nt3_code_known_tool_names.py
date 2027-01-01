"""Extracted from gama_harness (_nt3_code_known_tool_names) into gama_core.tools.nt3_code_known_tool_names; live harness context resolved at call time."""


def _nt3_code_known_tool_names(harness):
    """Sva poznata imena iz TOOLS + MCP cache/names (za validaciju GAMA_CODE_MODE_TOOLS)."""
    h = harness
    MCP_NAMES = h.MCP_NAMES
    TOOLS = h.TOOLS
    _NT3_CODE_ALLOW = h._NT3_CODE_ALLOW
    _NT3_CODE_BROAD_EXTRA = h._NT3_CODE_BROAD_EXTRA
    _mcp_cache_read = h._mcp_cache_read
    _names = set(_NT3_CODE_ALLOW) | set(_NT3_CODE_BROAD_EXTRA)
    try:
        for _t in TOOLS:
            if isinstance(_t, dict):
                _n = ((_t.get("function") or {}).get("name") or _t.get("name"))
                if _n:
                    _names.add(str(_n))
    except Exception:
        pass
    try:
        for _t in _mcp_cache_read() or []:
            if isinstance(_t, dict):
                _n = ((_t.get("function") or {}).get("name") or _t.get("name"))
                if _n:
                    _names.add(str(_n))
    except Exception:
        pass
    try:
        _names.update(str(x) for x in (MCP_NAMES or set()) if x)
    except Exception:
        pass
    return _names

