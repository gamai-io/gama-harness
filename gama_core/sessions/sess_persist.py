"""Extracted from gama_harness (_sess_persist) into gama_core.sessions.sess_persist; live harness context resolved at call time."""


def _sess_persist(harness):
    h = harness
    _SESS_LAST_WRITE = h._SESS_LAST_WRITE
    _SESS_PERSIST_LOCK = h._SESS_PERSIST_LOCK
    _sess_persist_locked = h._sess_persist_locked
    os = h.os
    time = h.time
    try:
        _min_s = float(os.environ.get("GAMA_SESS_PERSIST_MIN_S") or 0)
    except Exception:
        _min_s = 0.0
    if _min_s > 0 and (time.time() - _SESS_LAST_WRITE[0]) < _min_s:
        return None
    with _SESS_PERSIST_LOCK:
        _r = _sess_persist_locked()
        _SESS_LAST_WRITE[0] = time.time()
        return _r

