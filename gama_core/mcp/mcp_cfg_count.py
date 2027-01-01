"""Extracted from gama_harness (_mcp_cfg_count) into gama_core.mcp.mcp_cfg_count; live harness context resolved at call time."""


def _mcp_cfg_count(harness):
    """STATS_MCP_COUNT_V1: number of configured MCP servers without starting them."""
    h = harness
    WORKDIR = h.WORKDIR
    _MCP_CFG_N = h._MCP_CFG_N
    os = h.os
    if _MCP_CFG_N[0] is not None:
        return _MCP_CFG_N[0]
    try:
        import importlib.util as _ilu
        _sp=_ilu.spec_from_file_location("gama_mcp_stdio_cfg", os.path.join(WORKDIR,"gama_mcp_stdio.py"))
        _m=_ilu.module_from_spec(_sp); _sp.loader.exec_module(_m)
        _MCP_CFG_N[0]=len(_m.default_servers() or [])
    except Exception:
        _MCP_CFG_N[0]=0
    return _MCP_CFG_N[0]

