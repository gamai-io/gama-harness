"""Extracted from gama_harness (_deferred_enabled) into gama_core.agent.deferred_enabled; live harness context resolved at call time."""


def _deferred_enabled(harness):
    h = harness
    _deferred_full_enabled = h._deferred_full_enabled
    _no_limit = h._no_limit
    os = h.os
    if str(os.environ.get("GAMA_DEFERRED_TOOLS", "0")).strip().lower() in ("1", "true", "on", "yes"):
        return True
    try:
        return bool(_deferred_full_enabled() and _no_limit())
    except Exception:
        return False

