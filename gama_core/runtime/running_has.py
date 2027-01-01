"""Extracted from gama_harness (_running_has) into gama_core.runtime.running_has; live harness context resolved at call time."""


def _running_has(harness, sid):
    h = harness
    _RUNNING_LOCK = h._RUNNING_LOCK
    _RUNNING_SIDS = h._RUNNING_SIDS
    try:
        with _RUNNING_LOCK:
            return str(sid or "") in _RUNNING_SIDS
    except Exception:
        return False

