"""Extracted from gama_harness (_pilot_delegate) into gama_core.agent.pilot_delegate; live harness context resolved at call time."""


def _pilot_delegate(harness, name, args):
    h = harness
    _TOOL_REGISTRY_BYPASS = h._TOOL_REGISTRY_BYPASS
    _lg_dispatch = h._lg_dispatch
    _prev = bool(getattr(_TOOL_REGISTRY_BYPASS, "on", False))
    _TOOL_REGISTRY_BYPASS.on = True
    try:
        return _lg_dispatch(name, args)
    finally:
        _TOOL_REGISTRY_BYPASS.on = _prev

