"""Extracted from gama_harness (_apply_tool_limit) into gama_core.agent.apply_tool_limit; live harness context resolved at call time."""


def _apply_tool_limit(harness, tools):
    """TOOL_LIMIT_V1: benchmark/mode cap (N>0) with a deterministic priority order."""
    h = harness
    _TOOL_LIMIT_PRIORITY = h._TOOL_LIMIT_PRIORITY
    _lean_tool_name = h._lean_tool_name
    _tool_limit_n = h._tool_limit_n
    try:
        n = _tool_limit_n()
        if n <= 0 or not isinstance(tools, list) or len(tools) <= n:
            return tools
        by = {}
        for _t in tools:
            _nm = _lean_tool_name(_t)
            if _nm and _nm not in by:
                by[_nm] = _t
        out = []
        seen = set()
        for _nm in _TOOL_LIMIT_PRIORITY:
            if _nm in by and _nm not in seen:
                out.append(by[_nm]); seen.add(_nm)
                if len(out) >= n:
                    return out
        for _t in tools:
            _nm = _lean_tool_name(_t)
            if _t not in out and _nm not in seen:
                out.append(_t); seen.add(_nm)
                if len(out) >= n:
                    return out
        return out
    except Exception:
        return tools

