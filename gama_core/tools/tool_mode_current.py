"""Extracted from gama_harness (_tool_mode_current) into gama_core.tools.tool_mode_current; live harness context resolved at call time."""


def _tool_mode_current(harness, model=None):
    h = harness
    _TOOL_MODE_HIDDEN = h._TOOL_MODE_HIDDEN
    _TOOL_MODE_PUBLIC = h._TOOL_MODE_PUBLIC
    _TOOL_MODE_V = h._TOOL_MODE_V
    _lean_tools_enabled = h._lean_tools_enabled
    _tool_mode_admin = h._tool_mode_admin
    _tool_mode_default = h._tool_mode_default
    _tool_mode_norm = h._tool_mode_norm
    os = h.os
    try:
        m = _tool_mode_norm(_TOOL_MODE_V.get())
        if m and m in _TOOL_MODE_PUBLIC + _TOOL_MODE_HIDDEN:
            return m
        env_m = _tool_mode_norm(os.environ.get("GAMA_TOOL_MODE", "auto"))
        if env_m and env_m != "auto":
            if env_m in _TOOL_MODE_HIDDEN and not _tool_mode_admin():
                return _tool_mode_default()
            return env_m
    except Exception:
        pass
    return "lean" if _lean_tools_enabled(model) else _tool_mode_default()

