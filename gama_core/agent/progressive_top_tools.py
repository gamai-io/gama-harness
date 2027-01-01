"""Extracted from gama_harness (_progressive_top_tools) into gama_core.agent.progressive_top_tools; live harness context resolved at call time."""


def _progressive_top_tools(harness, text, tools, k):
    h = harness
    _PROGRESSIVE_CORE = h._PROGRESSIVE_CORE
    _REGISTRY = h._REGISTRY
    _TRAG = h._TRAG
    _load_tool_lazy = h._load_tool_lazy
    try:
        if _REGISTRY is not None and _REGISTRY.get().ready:
            _s = _REGISTRY.get().pick_tools(text, tools, k=int(k), core=_PROGRESSIVE_CORE)
            if _s:
                return _s
    except Exception:
        pass
    try:
        if _TRAG is not None:
            _s = _TRAG.pick(text, tools, k=int(k), core_names=_PROGRESSIVE_CORE)
            if _s:
                return _s
    except Exception:
        pass
    _m = _load_tool_lazy()
    if _m is not None:
        try:
            return _m.prompt_tools(str(text or ""), k=int(k), tools=tools)
        except Exception:
            pass
    return None

