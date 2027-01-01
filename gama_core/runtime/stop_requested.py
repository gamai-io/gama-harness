"""Extracted from gama_harness (stop_requested) into gama_core.runtime.stop_requested; live harness context resolved at call time."""


def stop_requested(harness, sid=None, token=None):
    """STOP_PER_SID_V2 (2026-10-22): global STOP_PATH is honored only if it exists;
    /stop without sid writes a client marker (never global), so other clients are unaffected.

    STOP_TTL_V1: stop is valid only if younger than GAMA_STOP_TTL (default 120s).
    """
    h = harness
    _STOP_TTL_LOG = h._STOP_TTL_LOG
    _stop_age = h._stop_age
    _stop_paths = h._stop_paths
    _stop_ttl = h._stop_ttl
    log = h.log
    os = h.os
    time = h.time
    try:
        _ttl = _stop_ttl()
        _paths = _stop_paths(sid, token)
        for _p in _paths:
            if not os.path.exists(_p):
                continue
            _a = _stop_age(_p)
            if _a is None:
                continue
            if _ttl > 0 and _a > _ttl:
                if time.time() - _STOP_TTL_LOG[0] > 60:
                    _STOP_TTL_LOG[0] = time.time()
                    log("STOP_TTL_V1: ignorisem %s (age=%.0fs > ttl=%.0fs)" % (os.path.basename(_p), _a, _ttl))
                continue
            return True
        return False
    except Exception:
        return False

