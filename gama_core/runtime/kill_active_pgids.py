"""Extracted from gama_harness (_kill_active_pgids) into gama_core.runtime.kill_active_pgids; live harness context resolved at call time."""


def _kill_active_pgids(harness, sid="", grace=0.25):
    """PROC_GROUP_KILL_V1: kill shell process groups started for this sid (or all if sid empty)."""
    h = harness
    _ACTIVE_PGIDS = h._ACTIVE_PGIDS
    _ACTIVE_PGIDS_LOCK = h._ACTIVE_PGIDS_LOCK
    os = h.os
    time = h.time
    try:
        import signal as _sig
        with _ACTIVE_PGIDS_LOCK:
            if sid:
                _pids = list(_ACTIVE_PGIDS.get(str(sid), set()))
                _ACTIVE_PGIDS.pop(str(sid), None)
            else:
                _pids = [p for v in _ACTIVE_PGIDS.values() for p in v]
                _ACTIVE_PGIDS.clear()
        for _pid in _pids:
            try:
                os.killpg(int(_pid), _sig.SIGTERM)
            except Exception:
                pass
        if _pids and grace:
            time.sleep(float(grace))
            for _pid in _pids:
                try:
                    os.killpg(int(_pid), _sig.SIGKILL)
                except Exception:
                    pass
        return len(_pids)
    except Exception:
        return 0

