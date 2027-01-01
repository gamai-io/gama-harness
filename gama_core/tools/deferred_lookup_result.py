"""Extracted from gama_harness (_deferred_lookup_result) into gama_core.tools.deferred_lookup_result; live harness context resolved at call time."""


def _deferred_lookup_result(harness, name):
    """UNKNOWN_TOOL_FALLBACK_V1: for an unknown tool return the closest schema instead of an error."""
    h = harness
    _deferred_enabled = h._deferred_enabled
    _deferred_query_norm = h._deferred_query_norm
    _load_tool_lazy = h._load_tool_lazy
    if not _deferred_enabled():
        return None
    _m = _load_tool_lazy()
    if _m is None:
        return None
    try:
        _found = _m.tool_search(_deferred_query_norm(name), k=5)
    except Exception:
        return None
    if not _found:
        return None
    _names = [(_t.get("function") or {}).get("name") for _t in _found]
    _names = [n for n in _names if n]
    return {"ok": False, "err": "unknown tool '%s' (not called)." % str(name)[:80],
            "tool_search": _found, "names": _names,
            "hint": "Tool was not executed; if appropriate, call it by the EXACT name from 'names' (schema is in 'tool_search')."}

