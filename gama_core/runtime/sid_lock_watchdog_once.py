"""Extracted from gama_harness (_sid_lock_watchdog_once) into gama_core.runtime.sid_lock_watchdog_once; live harness context resolved at call time."""


def _sid_lock_watchdog_once(harness, now=None):
    """SID_LOCK_STALE_V1: release lock only if there is no heartbeat for longer than the threshold.

    SID_LOCK_STALE_S_V1 (2026-12-01): threshold is configurable (GAMA_SID_LOCK_STALE_S, default 900)
    so it can be tested; per-step heartbeat (SID_LOCK_HEARTBEAT_V1) protects legitimate long turns.
    """
    h = harness
    _RUNNING_LOCK = h._RUNNING_LOCK
    _RUNNING_SIDS = h._RUNNING_SIDS
    _SID_LOCKS = h._SID_LOCKS
    _SID_LOCKS_LOCK = h._SID_LOCKS_LOCK
    _SID_LOCK_TS = h._SID_LOCK_TS
    _running_has = h._running_has
    os = h.os
    time = h.time
    try:
        _thr = float(os.environ.get("GAMA_SID_LOCK_STALE_S", "900") or 900)
    except Exception:
        _thr = 900.0
    _released = []
    try:
        _now = float(now if now is not None else time.time())
        with _SID_LOCKS_LOCK:
            for _s2, _t2 in list(_SID_LOCK_TS.items()):
                if _now - float(_t2 or 0) <= _thr:
                    continue
                try:  # SID_LOCK_LIVE_GUARD_V1: nikad ne otimaj lock zivom turnu
                    if _running_has(_s2):
                        continue
                    _s2s = str(_s2 or "")
                    with _RUNNING_LOCK:
                        _alive = [x for x in _RUNNING_SIDS
                                  if _s2s and (str(x) == _s2s or str(x).startswith(_s2s)
                                               or _s2s.startswith(str(x)))]
                    if _alive:
                        continue
                except Exception:
                    continue  # sumnja -> ne otimaj
                _lk2 = _SID_LOCKS.get(_s2)
                if _lk2 is not None and _lk2.locked():
                    try:
                        _lk2.release()
                        _released.append(str(_s2)[:40])
                        print("SID_LOCK_STALE_V1: force release", str(_s2)[:40], flush=True)
                    except Exception:
                        pass
                _SID_LOCK_TS.pop(_s2, None)
    except Exception:
        pass
    return _released

