"""Extracted from gama_harness (_busy_try_acquire) into gama_core.runtime.busy_try_acquire; live harness context resolved at call time."""


def _busy_try_acquire(harness):
    """Atomic global BUSY admission (same semantics as /chat): returns (ok, busy_before)."""
    h = harness
    BUSY = h.BUSY
    MAX_BUSY = h.MAX_BUSY
    _BUSY_ACT = h._BUSY_ACT
    _BUSY_LOCK = h._BUSY_LOCK
    time = h.time
    with _BUSY_LOCK:
        _b = BUSY[0]
        _BUSY_ACT[0] = time.time()
        if _b >= MAX_BUSY:
            return False, _b
        BUSY[0] += 1
        return True, _b

