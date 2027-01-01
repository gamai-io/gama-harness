"""Extracted from gama_harness (_busy_release_once_factory) into gama_core.runtime.busy_release_once_factory; live harness context resolved at call time."""


def _busy_release_once_factory(harness):
    """Return an idempotent release closure: decrement BUSY at most once."""
    h = harness
    BUSY = h.BUSY
    _BUSY_ACT = h._BUSY_ACT
    _BUSY_LOCK = h._BUSY_LOCK
    threading = h.threading
    time = h.time
    _done = [False]
    _lk = threading.Lock()

    def _rel():
        with _lk:
            if _done[0]:
                return False
            _done[0] = True
        with _BUSY_LOCK:
            BUSY[0] = max(0, BUSY[0] - 1)
            _BUSY_ACT[0] = time.time()
        return True
    return _rel

