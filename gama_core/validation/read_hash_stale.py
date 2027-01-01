"""Extracted from gama_harness (_read_hash_stale) into gama_core.validation.read_hash_stale; live harness context resolved at call time."""


def _read_hash_stale(harness, sid, path):
    """STALE_READ_GUARD_V1: file changed after our read (another process/session)."""
    h = harness
    _READ_HASH = h._READ_HASH
    _READ_HASH_LOCK = h._READ_HASH_LOCK
    _fh = h._fh
    os = h.os
    try:
        _k = (str(sid or ""), os.path.abspath(str(path)))
        with _READ_HASH_LOCK:
            _h = _READ_HASH.get(_k)
        if not _h or not os.path.isfile(path):
            return False
        return _fh(path)[:32] != _h
    except Exception:
        return False

