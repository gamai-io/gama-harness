"""Extracted from gama_harness (_nocache_requested) into gama_core.runtime.nocache_requested; live harness context resolved at call time."""


def _nocache_requested(harness, body, headers=None):
    h = harness
    try:
        if isinstance(body, dict) and body.get("nocache"):
            return True
    except Exception:
        pass
    try:
        if headers is not None:
            v = headers.get("X-Gama-Nocache") or headers.get("x-gama-nocache")
            if str(v or "").strip().lower() in ("1", "true", "yes", "on"):
                return True
    except Exception:
        pass
    return False

