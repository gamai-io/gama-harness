"""Extracted from gama_harness (_tool_mode_resolve) into gama_core.tools.tool_mode_resolve; live harness context resolved at call time."""


def _tool_mode_resolve(harness, requested=None, model=None, admin=False, token=None):
    """SMALL_MODEL_TOOL_MODES_V1: 3 public modes; max/business/cua only for admin token."""
    h = harness
    _TOOL_MODE_HIDDEN = h._TOOL_MODE_HIDDEN
    _TOOL_MODE_PUBLIC = h._TOOL_MODE_PUBLIC
    _lean_tools_enabled = h._lean_tools_enabled
    _tool_mode_admin = h._tool_mode_admin
    _tool_mode_default = h._tool_mode_default
    _tool_mode_norm = h._tool_mode_norm
    log = h.log
    os = h.os
    try:
        if token is not None and not admin:
            admin = _tool_mode_admin(token)
        req = _tool_mode_norm(requested)
        if not req:
            req = _tool_mode_norm(os.environ.get("GAMA_TOOL_MODE", "auto")) or "auto"
        if req == "auto":
            if _lean_tools_enabled(model):
                return "lean"
            return _tool_mode_default()
        if req in _TOOL_MODE_HIDDEN:
            if admin:
                return req
            log("TOOL_MODE_DENY_V1: hidden tool_mode '%s' without admin token -> %s" % (
                req, _tool_mode_default()), "warn")
            return _tool_mode_default()
        if req in _TOOL_MODE_PUBLIC:
            return req
    except Exception:
        pass
    return _tool_mode_default()

