"""Extracted from gama_harness (_clear_gw_cache) into gama_core.runtime.clear_gw_cache; live harness context resolved at call time."""


def _clear_gw_cache(harness):
    h = harness
    _mcp_bridge = h._mcp_bridge
    try:
        if _mcp_bridge is not None:
            _mcp_bridge.cache_clear()
    except Exception:
        pass

