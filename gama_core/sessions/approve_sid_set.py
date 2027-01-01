"""Extracted from gama_harness (_approve_sid_set) into gama_core.sessions.approve_sid_set; live harness context resolved at call time."""


def _approve_sid_set(harness, sid, on):
    h = harness
    _APPROVE_LOCK = h._APPROVE_LOCK
    _APPROVE_SIDS = h._APPROVE_SIDS
    time = h.time
    try:
        with _APPROVE_LOCK:
            if on:
                _APPROVE_SIDS[str(sid or "")] = time.time()
            else:
                _APPROVE_SIDS.pop(str(sid or ""), None)
    except Exception:
        pass

