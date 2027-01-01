"""Extracted from gama_harness (_slash_mcp_names) into gama_core.sessions.slash_mcp_names; live harness context resolved at call time."""


def _slash_mcp_names(harness):
    h = harness
    _MCPM = h._MCPM
    _mcp_is_mgr = h._mcp_is_mgr
    try:
        _cur = _MCPM[0]
        if _mcp_is_mgr(_cur) and hasattr(_cur, "_servers"):
            _sp = _cur._servers() or {}
            if hasattr(_sp, "keys"):
                return sorted(str(k) for k in _sp.keys())
            return sorted(str(x) for x in _sp)
    except Exception:
        pass
    return []

