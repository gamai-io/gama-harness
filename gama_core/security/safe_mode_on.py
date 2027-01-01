"""Extracted from gama_harness (_safe_mode_on) into gama_core.security.safe_mode_on; live harness context resolved at call time."""


def _safe_mode_on(harness):
    h = harness
    os = h.os
    try:
        return str(os.environ.get("GAMA_SAFE_MODE", "") or "").strip().lower() in (
            "1", "true", "on", "yes")
    except Exception:
        return False

