"""Extracted from gama_harness (_rewind_sid_lock) into gama_core.storage.rewind_sid_lock; live harness context resolved at call time."""


import contextlib as _rw_contextlib

@_rw_contextlib.contextmanager
def _rewind_sid_lock(harness, sid):
    h = harness
    _REWIND_LOCK = h._REWIND_LOCK
    _REWIND_LOCKS = h._REWIND_LOCKS
    _REWIND_LOCKS_MAX = h._REWIND_LOCKS_MAX
    threading = h.threading
    _key = str(sid or 'default')
    with _REWIND_LOCK:
        _ent = _REWIND_LOCKS.get(_key)
        if _ent is None:
            _ent = [threading.Lock(), 0]
            _REWIND_LOCKS[_key] = _ent
        else:
            _REWIND_LOCKS.move_to_end(_key)
        _ent[1] += 1
        if len(_REWIND_LOCKS) > _REWIND_LOCKS_MAX:
            for _k in [k for k, v in _REWIND_LOCKS.items() if v[1] <= 0]:
                if len(_REWIND_LOCKS) <= _REWIND_LOCKS_MAX:
                    break
                _REWIND_LOCKS.pop(_k, None)
    try:
        with _ent[0]:
            yield
    finally:
        with _REWIND_LOCK:
            _ent[1] -= 1
