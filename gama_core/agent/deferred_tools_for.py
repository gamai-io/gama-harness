"""Extracted from gama_harness (_deferred_tools_for) into gama_core.agent.deferred_tools_for; live harness context resolved at call time."""


def _deferred_tools_for(harness, text, tools):
    """CORE + top-k relevant schemas for the text + tool_search (None if the module is missing)."""
    h = harness
    _deferred_k = h._deferred_k
    _deferred_query_norm = h._deferred_query_norm
    _deferred_topup = h._deferred_topup
    _load_tool_lazy = h._load_tool_lazy
    log = h.log
    _m = _load_tool_lazy()
    if _m is None:
        return None
    _tools = list(tools or [])
    try:
        _sel = _m.prompt_tools(str(text or ""), k=_deferred_k(), tools=_tools)
    except Exception as _e:
        try:
            log("DEFERRED_TOOLS_V1: prompt_tools greska (%s)" % str(_e)[:120], "warn")
        except Exception:
            pass
        return None
    # DEFERRED_TOPUP_V1: lexical filter lets synonyms through ("gama who" -> fleet has score 0),
    try:
        _topn = min(_deferred_topup(), _deferred_k())
        if _topn > 0 and str(text or "").strip():
            _seen = {(t.get("function") or {}).get("name") for t in _sel}
            for _t in _m.tool_search(_deferred_query_norm(text), k=_topn, tools=_tools):
                _n = (_t.get("function") or {}).get("name")
                if _n and _n not in _seen:
                    _seen.add(_n)
                    _sel.append(_t)
    except Exception:
        pass
    return _sel

