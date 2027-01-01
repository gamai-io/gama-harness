"""Extracted from gama_harness (_running_add) into gama_core.runtime.running_add; live harness context resolved at call time."""


def _running_add(harness, sid):
    h = harness
    _RUNNING_LOCK = h._RUNNING_LOCK
    _RUNNING_SIDS = h._RUNNING_SIDS
    try:
        with _RUNNING_LOCK:
            _RUNNING_SIDS.add(str(sid or ""))
    except Exception:
        return

