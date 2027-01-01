"""Extracted from gama_harness (_profile_tool_blocked) into gama_core.agent.profile_tool_blocked; live harness context resolved at call time."""


def _profile_tool_blocked(harness, name):
    """True if the tool is machine-related (swarm/dag/fleet/hc/hands/run_program) and code profile removes it."""
    h = harness
    _PROF_MACHINE_NAMES = h._PROF_MACHINE_NAMES
    _PROF_MACHINE_PREFIX = h._PROF_MACHINE_PREFIX
    _tool_canon = h._tool_canon
    try:
        n = _tool_canon(str(name or ""))
    except Exception:
        n = str(name or "")
    if not n:
        return False
    if n in _PROF_MACHINE_NAMES:
        return True
    return any(n.startswith(p) for p in _PROF_MACHINE_PREFIX)

