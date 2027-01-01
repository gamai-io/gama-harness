"""Extracted from gama_harness (_tool_index) into gama_core.tools.tool_index; live harness context resolved at call time."""


def _tool_index(harness):
    h = harness
    TOOLS = h.TOOLS
    all_tools = h.all_tools
    idx = {}
    try:
        _all = []
        try:
            _all = list(all_tools() or [])
        except Exception:
            _all = list(TOOLS or [])
        for t in _all:
            fn = t.get("function") or t or {}
            if fn.get("name"):
                idx[fn["name"]] = fn
        for t in (TOOLS or []):
            fn = t.get("function") or {}
            if fn.get("name") and fn["name"] not in idx:
                idx[fn["name"]] = fn
    except Exception:
        pass
    return idx

