"""Extracted from gama_harness (_busy_watchdog) into gama_core.runtime.busy_watchdog; live harness context resolved at call time."""


def _busy_watchdog(harness):
    h = harness
    BUSY = h.BUSY
    _BUSY_ACT = h._BUSY_ACT
    _BUSY_LOCK = h._BUSY_LOCK
    _BUSY_SINCE = h._BUSY_SINCE
    _sid_lock_watchdog_once = h._sid_lock_watchdog_once
    import time as _t
    while True:
        _t.sleep(10)
        try:
            if BUSY[0] > 0:
                if _BUSY_SINCE[0] == 0:
                    _BUSY_SINCE[0] = _t.time()
                elif _t.time() - _BUSY_SINCE[0] > 900 and (_BUSY_ACT[0] == 0 or (_t.time() - _BUSY_ACT[0]) > 900):
                    print("BUSY_WATCHDOG_V2: reset busy", BUSY[0], "-> 0 (nema aktivnosti 900s)", flush=True)
                    with _BUSY_LOCK:
                        BUSY[0] = 0
                    _BUSY_SINCE[0] = 0
            else:
                _BUSY_SINCE[0] = 0
            _sid_lock_watchdog_once()
        except Exception:
            pass

