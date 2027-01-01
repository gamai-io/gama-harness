"""Extracted from gama_harness (_sandbox_level) into gama_core.security.sandbox_level; live harness context resolved at call time."""


def _sandbox_level(harness):
    h = harness
    _SANDBOX_LEVELS = h._SANDBOX_LEVELS
    os = h.os
    try:
        _v = str(os.environ.get("GAMA_SANDBOX_LEVEL", "workspace")).strip().lower()
        return _v if _v in _SANDBOX_LEVELS else "workspace"
    except Exception:
        return "workspace"

