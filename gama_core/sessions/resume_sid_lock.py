"""Extracted from gama_harness (_resume_sid_lock) into gama_core.sessions.resume_sid_lock; live harness context resolved at call time."""


import contextlib as _rw_contextlib

@_rw_contextlib.contextmanager
def _resume_sid_lock(harness, sid):
    h = harness
    _RESUME_LOCK = h._RESUME_LOCK
    _RESUME_LOCKS = h._RESUME_LOCKS
    _RESUME_LOCKS_MAX = h._RESUME_LOCKS_MAX
    threading = h.threading
    _key = str(sid or 'default')[:80]
    with _RESUME_LOCK:
        _ent = _RESUME_LOCKS.get(_key)
        if _ent is None:
            _ent = [threading.Lock(), 0]
            _RESUME_LOCKS[_key] = _ent
        else:
            _RESUME_LOCKS.move_to_end(_key)
        _ent[1] += 1
        if len(_RESUME_LOCKS) > _RESUME_LOCKS_MAX:
            for _k in [k for k, v in _RESUME_LOCKS.items() if v[1] <= 0]:
                if len(_RESUME_LOCKS) <= _RESUME_LOCKS_MAX:
                    break
                _RESUME_LOCKS.pop(_k, None)
    try:
        with _ent[0]:
            yield
    finally:
        with _RESUME_LOCK:
            _ent[1] -= 1
