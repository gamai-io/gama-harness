"""Extracted from gama_harness (_profile_machine_requested) into gama_core.security.profile_machine_requested; live harness context resolved at call time."""


def _profile_machine_requested(harness, text):
    """Whether the user EXPLICITLY asks for swarm/dag/fleet/HC/machine/computer (then tools remain allowed)."""
    h = harness
    _PROF_MACHINE_RE = h._PROF_MACHINE_RE
    _re = h._re
    try:
        return bool(_re.search(_PROF_MACHINE_RE, str(text or ""), _re.I))
    except Exception:
        return False

