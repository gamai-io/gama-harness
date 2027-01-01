"""Extracted from gama_harness (_tool_mode_default) into gama_core.tools.tool_mode_default; live harness context resolved at call time."""


def _tool_mode_default(harness):
    """OPENCODE_PARITY_DEFAULT_V1: owner/private (non-external) defaults to the focused
    30-tool code set (like OpenCode's always-visible core tools); public external stays
    on lean unless GAMA_TOOL_MODE_DEFAULT overrides it."""
    h = harness
    _external_profile = h._external_profile
    _tool_mode_norm = h._tool_mode_norm
    os = h.os
    try:
        _raw = str(os.environ.get("GAMA_TOOL_MODE_DEFAULT", "") or "").strip()
        if _raw:
            _v = _tool_mode_norm(_raw)
            if _v:
                return _v
        if not _external_profile():
            return "code"
    except Exception:
        pass
    return "lean"

