"""Extracted from gama_harness (_deferred_tool_search) into gama_core.tools.deferred_tool_search; live harness context resolved at call time."""


def _deferred_tool_search(harness, args):
    """TOOL_SEARCH handler: return top-k schemas from the whole catalog (read-only, does not break the loop)."""
    h = harness
    _deferred_query_norm = h._deferred_query_norm
    _load_tool_lazy = h._load_tool_lazy
    _m = _load_tool_lazy()
    if _m is None:
        return {"ok": False, "err": "gama_tool_lazy is unavailable; use list_tools/help."}
    _a = args if isinstance(args, dict) else {}
    _q = _deferred_query_norm(_a.get("query") or _a.get("name") or "")
    if not _q:
        return {"ok": False, "err": "tool_search requires 'query' (what the tool should do)."}
    try:
        _k = max(1, min(int(_a.get("k") or 10), 25))
    except Exception:
        _k = 10
    try:
        _found = _m.tool_search(_q, k=_k)
    except Exception as _e:
        return {"ok": False, "err": "tool_search: %s" % str(_e)[:160]}
    _names = [(_t.get("function") or {}).get("name") for _t in (_found or [])]
    _names = [n for n in _names if n]
    return {"ok": True, "query": _q, "tools": _found or [], "names": _names,
            "hint": "These tools are now available by name; call the right one via tool_calls."}

