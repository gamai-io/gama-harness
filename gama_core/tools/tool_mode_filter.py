"""Extracted from gama_harness (_tool_mode_filter) into gama_core.tools.tool_mode_filter; live harness context resolved at call time."""


def _tool_mode_filter(harness, tools, mode, text="", model=None):
    h = harness
    _TOOL_MODE_LISTS = h._TOOL_MODE_LISTS
    _lean_filter_tools = h._lean_filter_tools
    _lean_tool_name = h._lean_tool_name
    try:
        if not isinstance(tools, list) or not tools:
            return tools
        if mode in ("max", "full"):
            return tools
        if mode == "lean":
            return _lean_filter_tools(tools, text, model=None)
        names = _TOOL_MODE_LISTS.get(str(mode or ""))
        if not names:
            return tools
        by = {}
        for _t in tools:
            _n = _lean_tool_name(_t)
            if _n and _n not in by:
                by[_n] = _t
        out = []
        seen = set()
        for _n in names:
            if _n in by and _n not in seen:
                out.append(by[_n]); seen.add(_n)
        return out or tools[:30]
    except Exception:
        return tools

