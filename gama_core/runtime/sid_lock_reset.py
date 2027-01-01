"""Extracted from gama_harness (_sid_lock_reset) into gama_core.runtime.sid_lock_reset; live harness context resolved at call time."""


def _sid_lock_reset(harness, sid):
    """STOP_LOCK_RESET_V1 -> STOP_NO_PARALLEL_V1 (2026-12-01).

    Before: replacing the Lock object let a NEW turn run in parallel with the old one (the old one
    holds the old object) -> duplicate tools/writes. Now: if the lock is busy, we do NOT replace it
    (the old turn exits on stop-flag, the new one waits); if not busy, a fresh lock is a no-op.
    """
    h = harness
    _SID_LOCKS = h._SID_LOCKS
    _SID_LOCKS_LOCK = h._SID_LOCKS_LOCK
    threading = h.threading
    try:
        with _SID_LOCKS_LOCK:
            _k = str(sid or "default")
            _lk = _SID_LOCKS.get(_k)
            if _lk is not None and _lk.locked():
                return False
            _SID_LOCKS[_k] = threading.Lock()
            return True
    except Exception:
        return False

