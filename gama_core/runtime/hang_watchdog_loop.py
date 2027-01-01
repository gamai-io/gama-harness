"""Extracted from gama_harness (_hang_watchdog_loop) into gama_core.runtime.hang_watchdog_loop; live harness context resolved at call time."""


def _hang_watchdog_loop(harness):
    h = harness
    _MAIN_BLOCK = h._MAIN_BLOCK
    _dump_threads = h._dump_threads
    _main_blocked_for = h._main_blocked_for
    _stale_requests = h._stale_requests
    log = h.log
    os = h.os
    threading = h.threading
    time = h.time
    try:
        _after = float(os.environ.get("GAMA_HANG_AFTER_S", "300") or 300)
    except Exception:
        _after = 300.0
    _last = 0.0
    while True:
        time.sleep(20)
        try:
            _now = time.time()
            _stale = _stale_requests(_now, _after)
            _blk = _main_blocked_for()
            _why = ""
            if _stale:
                _why = "stale=%d (najstariji %.0fs)" % (len(_stale), _stale[0].get("age") or 0)
            elif _blk > 120:
                _why = "main_blocked=%.0fs frame=%s" % (_blk, _MAIN_BLOCK.get("sig") or "?")
            if _why and (_now - _last) >= 120:
                _p = _dump_threads()
                _last = _now
                try:
                    _n = len(threading.enumerate())
                except Exception:
                    _n = -1
                log("HANG_WATCHDOG: %s threads=%d dump=%s" % (_why, _n, _p or "-"), "warning")
        except Exception:
            pass

