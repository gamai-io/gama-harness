"""Extracted from gama_harness (_pgid_unregister) into gama_core.runtime.pgid_unregister; live harness context resolved at call time."""


def _pgid_unregister(harness, pid, sid=""):
    h = harness
    _ACTIVE_PGIDS = h._ACTIVE_PGIDS
    _ACTIVE_PGIDS_LOCK = h._ACTIVE_PGIDS_LOCK
    try:
        with _ACTIVE_PGIDS_LOCK:
            _s = _ACTIVE_PGIDS.get(str(sid or ""))
            if _s:
                _s.discard(int(pid))
                if not _s:
                    _ACTIVE_PGIDS.pop(str(sid or ""), None)
    except Exception:
        pass

