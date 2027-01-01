"""Extracted from gama_harness (_toolset_union) into gama_core.tools.toolset_union; live harness context resolved at call time."""


def _toolset_union(harness, tools, tset, catalog=None):
    """TOOLSET_V1 + DEFERRED: an explicit allowlist must be visible even when deferred is ON."""
    h = harness
    _tool_canon = h._tool_canon
    all_tools = h.all_tools
    _tools = list(tools or [])
    if not tset:
        return _tools
    try:
        _cat = list(catalog if catalog is not None else all_tools())
    except Exception:
        _cat = []
    _have = {_tool_canon((t.get("function") or {}).get("name")) for t in _tools}
    for _t in _cat:
        _n = _tool_canon((_t.get("function") or {}).get("name"))
        if _n in tset and _n not in _have:
            _tools.append(_t)
            _have.add(_n)
    return _tools

