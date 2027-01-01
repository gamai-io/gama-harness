"""Extracted from gama_harness (_tool_gput) into gama_core.tools.tool_gput; live harness context resolved at call time."""


def _tool_gput(harness, key, result):
    h = harness
    _TOOL_CACHE_G = h._TOOL_CACHE_G
    _TOOL_CACHE_TTL = h._TOOL_CACHE_TTL
    time = h.time
    try:
        if len(_TOOL_CACHE_G) > 300:
            _now = time.time()
            for _k in [k for k, v in list(_TOOL_CACHE_G.items()) if (_now - v[0]) > _TOOL_CACHE_TTL]:
                _TOOL_CACHE_G.pop(_k, None)
            if len(_TOOL_CACHE_G) > 300:
                _TOOL_CACHE_G.clear()
        _TOOL_CACHE_G[key] = (time.time(), result)
    except Exception:
        pass

