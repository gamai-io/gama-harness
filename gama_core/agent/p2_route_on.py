"""Extracted from gama_harness (_p2_route_on) into gama_core.agent.p2_route_on; live harness context resolved at call time."""


def _p2_route_on(harness, mode):
    """P2_DEFAULT_ROUTE_V1 (20.12.2026): GAMA_AGENT_LOOP: 0/off -> monolit; 1/on -> svi
    modovi; prazno -> default write (code/write rute), read/plan ostaju opt-in."""
    h = harness
    _external_profile = h._external_profile
    os = h.os
    v = str(os.environ.get("GAMA_AGENT_LOOP", "") or "").strip().lower()
    if v in ("0", "false", "off", "no", "none"):
        return False
    if v in ("1", "true", "on", "yes"):
        return bool(mode)
    if _external_profile():
        return False
    return mode == "write"

