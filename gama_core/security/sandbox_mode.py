"""Extracted from gama_harness (_sandbox_mode) into gama_core.security.sandbox_mode; live harness context resolved at call time."""


def _sandbox_mode(harness):
    h = harness
    os = h.os
    try:
        _v = os.environ.get("GAMA_SANDBOX")
        if _v is None or not str(_v).strip():
            return "workspace"
        return str(_v).strip().lower()
    except Exception:
        return "workspace"

