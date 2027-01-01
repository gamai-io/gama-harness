"""Extracted from gama_harness (_tool_mode_norm) into gama_core.tools.tool_mode_norm; live harness context resolved at call time."""


def _tool_mode_norm(harness, v):
    h = harness
    _TOOL_MODE_ALIASES = h._TOOL_MODE_ALIASES
    _TOOL_MODE_HIDDEN = h._TOOL_MODE_HIDDEN
    _TOOL_MODE_PUBLIC = h._TOOL_MODE_PUBLIC
    x = str(v or "").strip().lower().replace("-", "_").replace(" ", "_")
    if x in _TOOL_MODE_ALIASES:
        return _TOOL_MODE_ALIASES[x]
    if x in _TOOL_MODE_PUBLIC or x in _TOOL_MODE_HIDDEN:
        return x
    return ""

