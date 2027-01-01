"""Extracted from gama_harness (_sid_lock) into gama_core.runtime.sid_lock; live harness context resolved at call time."""


def _sid_lock(harness, sid):
    h = harness
    _SID_LOCKS = h._SID_LOCKS
    _SID_LOCKS_LOCK = h._SID_LOCKS_LOCK
    threading = h.threading
    sid = sid or "default"
    with _SID_LOCKS_LOCK:
        lk = _SID_LOCKS.get(sid)
        if lk is None:
            lk = threading.Lock()
            _SID_LOCKS[sid] = lk
            if len(_SID_LOCKS) > 2000:
                for _k in list(_SID_LOCKS.keys()):
                    if _k == sid:
                        continue
                    _l2 = _SID_LOCKS.get(_k)
                    if _l2 is not None and not _l2.locked():
                        _SID_LOCKS.pop(_k, None)
                    if len(_SID_LOCKS) <= 1000:
                        break
        return lk

