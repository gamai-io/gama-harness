"""Extracted from gama_harness (gama_interrupt_busy_sid); live harness context resolved at call time."""


def interrupt_busy_sid(harness, sid, sk, timeout=8.0):
    h = harness
    _STOP_FLAGS = h._STOP_FLAGS
    _STOP_FLAGS_LOCK = h._STOP_FLAGS_LOCK
    _stop_file = h._stop_file
    _stop_file_legacy = h._stop_file_legacy
    log = h.log
    os = h.os
    try:
        if sk is None:
            return True
        if not sk.locked():
            # SID_LOCK_ACQUIRE_V1 (2026-11-30, concurrency hunt): previously returned True without
            # acquire, so 4 parallel turns of the same sid ran simultaneously (history got mixed).
            _ok0 = bool(sk.acquire(timeout=max(0.05, float(timeout))))
            if _ok0:
                # leftover in-memory stop-flag was for the PREVIOUS turn -> clear it
                try:
                    with _STOP_FLAGS_LOCK:
                        _STOP_FLAGS.pop(str(sid or ""), None)
                except Exception:
                    pass
            return _ok0
        _sid = str(sid or "")
        if _sid:
            _STOP_FLAGS[_sid] = True
            try:
                with open(_stop_file(_sid), "w", encoding="utf-8") as _f:
                    _f.write("interrupt new message\n")
            except Exception:
                pass
        log("NEW_MSG_INTERRUPT_V1: sid=%s - prekidam prethodni zahtjev" % _sid[:24])
        _got = bool(sk.acquire(timeout=timeout))
        if _got:
            # INTERRUPT_FLAG_RESET_V1 (2026-11-30): stop-flag/marker was for the PREVIOUS turn;
            try:
                with _STOP_FLAGS_LOCK:
                    _STOP_FLAGS.pop(_sid, None)
                for _pf in (_stop_file(_sid), _stop_file_legacy(_sid)):
                    if _pf:
                        try:
                            os.remove(_pf)
                        except Exception:
                            pass
            except Exception:
                pass
        return _got
    except Exception:
        return True


