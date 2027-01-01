"""Extracted from gama_harness (_jr_schedule_rotate) into gama_core.storage.jr_schedule_rotate; live harness context resolved at call time."""


def _jr_schedule_rotate(harness, p):
    """Nonblocking: if _JR_LOCK is busy, skip (the next append will try again)."""
    h = harness
    _JR_LOCK = h._JR_LOCK
    _JR_ROT_PENDING = h._JR_ROT_PENDING
    _jr_rotate = h._jr_rotate
    threading = h.threading
    if not _JR_LOCK.acquire(blocking=False):
        return False
    try:
        if p in _JR_ROT_PENDING:
            return False
        _JR_ROT_PENDING.add(p)
    finally:
        _JR_LOCK.release()
    try:
        threading.Thread(target=_jr_rotate, args=(p,), name="jr-rotate", daemon=True).start()
        return True
    except Exception:
        with _JR_LOCK:
            _JR_ROT_PENDING.discard(p)
        return False

