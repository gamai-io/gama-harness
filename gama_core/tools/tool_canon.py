"""Extracted from gama_harness (_tool_canon) into gama_core.tools.tool_canon; live harness context resolved at call time."""


def _tool_canon(harness, name):
    """HOOKS_V1: tool name in canonical form (sister aliases + plugin prefix)."""
    h = harness
    _TOOL_ALIAS = h._TOOL_ALIAS
    n = str(name or "")
    if not n:
        return ""
    return _TOOL_ALIAS.get(n, n)

