"""Extracted from gama_harness (_register_registry_pilot) into gama_core.tools.register_registry_pilot; live harness context resolved at call time."""


def _register_registry_pilot(harness):
    """TOOL_REGISTRY_PILOT_V1: register 5 ToolSpecs (delegate to existing implementation)."""
    h = harness
    _pilot_delegate = h._pilot_delegate
    _tool_registry_pilot_enabled = h._tool_registry_pilot_enabled
    log = h.log
    try:
        if not _tool_registry_pilot_enabled():
            return 0
        from gama_tools.pilot_specs import pilot_specs as _ps
        from gama_tools.registry import register_spec as _rs
        n = 0
        for _sp in _ps(_pilot_delegate):
            if _rs(_sp):
                n += 1
        return n
    except Exception as _rpe:
        try:
            log("TOOL_REGISTRY_PILOT_V1 skip: %s" % str(_rpe)[:120])
        except Exception:
            pass
        return 0

