"""Extracted from gama_harness (_tool_gget) into gama_core.tools.tool_gget; live harness context resolved at call time."""


def _tool_gget(harness, key):
    h = harness
    _TOOL_CACHE_G = h._TOOL_CACHE_G
    _TOOL_CACHE_TTL = h._TOOL_CACHE_TTL
    time = h.time
    try:
        _e = _TOOL_CACHE_G.get(key)
        if not _e:
            return None
        if (time.time() - _e[0]) > _TOOL_CACHE_TTL:
            _TOOL_CACHE_G.pop(key, None)
            return None
        return _e[1]
    except Exception:
        return None

