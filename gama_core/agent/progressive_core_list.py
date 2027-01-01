"""Extracted from gama_harness (_progressive_core_list) into gama_core.agent.progressive_core_list; live harness context resolved at call time."""


def _progressive_core_list(harness, tools):
    h = harness
    _PROGRESSIVE_CORE = h._PROGRESSIVE_CORE
    _tool_canon = h._tool_canon
    _tool_search_core_schema = h._tool_search_core_schema
    _by_raw = {}
    _by_canon = {}
    for _t in (tools or []):
        _raw = (_t.get("function") or {}).get("name")
        if _raw and _raw not in _by_raw:
            _by_raw[_raw] = _t
        _n = _tool_canon(_raw)
        if _n and _n not in _by_canon:
            _by_canon[_n] = _t
    _out = []
    for _n in _PROGRESSIVE_CORE:
        if _n == "tool_search":
            _out.append(_tool_search_core_schema())
        elif _n in _by_raw:
            _out.append(_by_raw[_n])
        elif _n in _by_canon:
            _out.append(_by_canon[_n])
    return _out

