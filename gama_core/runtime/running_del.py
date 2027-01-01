"""Extracted from gama_harness (_running_del) into gama_core.runtime.running_del; live harness context resolved at call time."""


def _running_del(harness, sid):
    h = harness
    _RUNNING_LOCK = h._RUNNING_LOCK
    _RUNNING_SIDS = h._RUNNING_SIDS
    try:
        with _RUNNING_LOCK:
            _RUNNING_SIDS.discard(str(sid or ""))
    except Exception:
        return

