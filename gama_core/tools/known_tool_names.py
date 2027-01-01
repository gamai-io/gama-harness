"""Extracted from gama_harness (_known_tool_names) into gama_core.tools.known_tool_names; live harness context resolved at call time."""


def _known_tool_names(harness):
    """KNOWN_TOOLS_V1: prevent a call to a made-up tool (e.g. 'route') from going to the MCP proxy."""
    h = harness
    MCP_TOOLS = h.MCP_TOOLS
    _HANDLER_NAMES = h._HANDLER_NAMES
    _KNOWN_TOOLS = h._KNOWN_TOOLS
    _ext_names = h._ext_names
    all_tools = h.all_tools
    time = h.time
    try:
        if time.time() - _KNOWN_TOOLS["ts"] < 60 and _KNOWN_TOOLS["names"]:
            return _KNOWN_TOOLS["names"]
    except Exception:
        pass
    _n = set(_HANDLER_NAMES)
    try:
        for _t in all_tools():
            _fn = (_t.get("function") or {}).get("name")
            if _fn:
                _n.add(_fn)
    except Exception:
        pass
    try:
        _n |= {t.get("name") for t in (MCP_TOOLS or []) if isinstance(t, dict) and t.get("name")}
    except Exception:
        pass
    try:  # EXT_NAMES_IN_KNOWN_V1
        _n |= _ext_names()
    except Exception:
        pass
    _KNOWN_TOOLS["names"] = _n
    _KNOWN_TOOLS["ts"] = time.time()
    return _n

