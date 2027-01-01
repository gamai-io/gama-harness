"""Extracted from gama_harness (_stop_flag_get) into gama_core.runtime.stop_flag_get; live harness context resolved at call time."""


def _stop_flag_get(harness, sid):
    h = harness
    _STOP_FLAGS = h._STOP_FLAGS
    _STOP_FLAGS_LOCK = h._STOP_FLAGS_LOCK
    _stop_ttl = h._stop_ttl
    time = h.time
    _s = str(sid or "").strip()
    if not _s:
        return False
    try:
        _ttl = _stop_ttl()
    except Exception:
        _ttl = 120.0
    with _STOP_FLAGS_LOCK:
        _ts = _STOP_FLAGS.get(_s)
        if not _ts:
            return False
        if _ttl > 0 and (time.time() - _ts) > _ttl:
            _STOP_FLAGS.pop(_s, None)
            return False
        return True

