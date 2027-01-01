"""Extracted from gama_harness (_pgid_register) into gama_core.runtime.pgid_register; live harness context resolved at call time."""


def _pgid_register(harness, pid, sid=""):
    h = harness
    _ACTIVE_PGIDS = h._ACTIVE_PGIDS
    _ACTIVE_PGIDS_LOCK = h._ACTIVE_PGIDS_LOCK
    try:
        with _ACTIVE_PGIDS_LOCK:
            _ACTIVE_PGIDS.setdefault(str(sid or ""), set()).add(int(pid))
    except Exception:
        pass

