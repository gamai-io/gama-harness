"""Extracted from gama_harness (_prov_off) into gama_core.llm.prov_off; live harness context resolved at call time."""


def _prov_off(harness, p):
    """PROV_OFF_V1: provider disabled from rotation (tier=off/disabled or enabled:false)."""
    h = harness
    try:
        if not isinstance(p, dict):
            return True
        if p.get("enabled") is False:
            return True
        return str(p.get("tier") or "").lower() in ("off", "disabled", "none")
    except Exception:
        return False

