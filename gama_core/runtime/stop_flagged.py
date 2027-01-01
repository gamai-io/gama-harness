"""Extracted from gama_harness (_stop_flagged) into gama_core.runtime.stop_flagged; live harness context resolved at call time."""


def _stop_flagged(harness, sid):
    """In-memory stop flag OR fresh stop file for the sid (no global/client)."""
    h = harness
    _stop_age = h._stop_age
    _stop_file = h._stop_file
    _stop_file_legacy = h._stop_file_legacy
    _stop_flag_get = h._stop_flag_get
    _stop_ttl = h._stop_ttl
    if _stop_flag_get(sid):
        return True
    try:
        _s = str(sid or "").strip()
        if not _s:
            return False
        _ttl = _stop_ttl()
        for _p in (_stop_file(_s), _stop_file_legacy(_s)):
            if not _p:
                continue
            _a = _stop_age(_p)
            if _a is None:
                continue
            if _ttl <= 0 or _a <= _ttl:
                return True
    except Exception:
        pass
    return False

