"""Extracted from gama_harness (_mcp_cache_read) into gama_core.mcp.mcp_cache_read; live harness context resolved at call time."""


def _mcp_cache_read(harness):
    h = harness
    _MCP_CACHE_F = h._MCP_CACHE_F
    json = h.json
    try:
        with open(_MCP_CACHE_F) as _f:
            return json.load(_f) or []
    except Exception:
        return []

