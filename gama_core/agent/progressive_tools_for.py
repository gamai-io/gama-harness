"""Extracted from gama_harness (_progressive_tools_for) into gama_core.agent.progressive_tools_for; live harness context resolved at call time."""


def _progressive_tools_for(harness, text, tools, level):
    h = harness
    _PROGRESSIVE_TOP_K = h._PROGRESSIVE_TOP_K
    _progressive_core_list = h._progressive_core_list
    _progressive_top_tools = h._progressive_top_tools
    _tools = list(tools or [])
    _lvl = int(level)
    if _lvl <= 0:
        return _progressive_core_list(_tools)
    if _lvl == 1:
        _pos = _progressive_top_tools(text, _tools, _PROGRESSIVE_TOP_K)
        if not _pos:
            return _tools
        _out = _progressive_core_list(_tools)
        _have = {(_t.get("function") or {}).get("name") for _t in _out}
        for _t in list(_pos)[:_PROGRESSIVE_TOP_K]:
            _n = (_t.get("function") or {}).get("name")
            if _n and _n not in _have:
                _have.add(_n)
                _out.append(_t)
        return _out
    return _tools

