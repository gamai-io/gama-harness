"""Extracted from gama_harness (_health_mcp_fast) into gama_core.mcp.health_mcp_fast; live harness context resolved at call time."""


def _health_mcp_fast(harness):
    """Fast read of the MCP server count without locks, stdio ping, or network."""
    h = harness
    _MCPM = h._MCPM
    _mcp_cfg_count = h._mcp_cfg_count
    _mcp_is_mgr = h._mcp_is_mgr
    try:
        _mg = _MCPM[0]
        if _mcp_is_mgr(_mg):
            _srvs = getattr(_mg, "servers", None) or {}
            _vals = list(_srvs.values())
            if _vals:
                _alive = sum(
                    1 for _c in _vals
                    if getattr(_c, "proc", None) is not None and getattr(_c.proc, "poll", lambda: 1)() is None
                )
                return len(_vals), (_alive if _alive > 0 else len(_vals))
        _cfg_n = int(_mcp_cfg_count() or 0)
        return _cfg_n, _cfg_n
    except Exception:
        return 0, 0

