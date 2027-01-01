"""Extracted from gama_harness (_sess_isolation_on) into gama_core.sessions.sess_isolation_on; live harness context resolved at call time."""


def _sess_isolation_on(harness):
    """True only when multi-token auth is enabled and isolation is not explicitly disabled."""
    h = harness
    os = h.os
    try:
        _flag = str(os.environ.get("GAMA_AUTH_TOKENS", "") or "").strip().lower()
        if _flag not in ("1", "true", "on", "yes"):
            return False
        if str(os.environ.get("GAMA_SESS_ISOLATION", "1") or "1").strip() == "0":
            return False
        return True
    except Exception:
        return False

