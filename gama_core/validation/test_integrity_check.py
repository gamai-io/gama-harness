"""Extracted from gama_harness (_test_integrity_check) into gama_core.validation.test_integrity_check; live harness context resolved at call time."""


def _test_integrity_check(harness, sid, cwd):
    """Return {tampered,new} and lock the first-seen state of the tests."""
    _h = harness
    _TEST_EDIT_OK = _h._TEST_EDIT_OK
    _TEST_LOCK = _h._TEST_LOCK
    _TEST_LOCK_LOCK = _h._TEST_LOCK_LOCK
    _TEST_TAMPER = _h._TEST_TAMPER
    _test_snapshot = _h._test_snapshot
    os = _h.os
    _sid = str(sid or "")
    _now = _test_snapshot(cwd)
    if not _now:
        return {"tampered": [], "new": []}
    if _TEST_EDIT_OK.get(_sid):
        with _TEST_LOCK_LOCK:
            _prev0 = _TEST_LOCK.get(_sid) or {}
            _new0 = [p for p in _now if p not in _prev0]
            _TEST_LOCK[_sid] = dict(_now)
            return {"tampered": [], "new": _new0}
    with _TEST_LOCK_LOCK:
        _prev = _TEST_LOCK.get(_sid) or {}
        if not _prev:
            _TEST_LOCK[_sid] = dict(_now)
            return {"tampered": [], "new": []}
        _tam = [p for p, h in _prev.items() if p in _now and _now[p] != h]
        _gone = [p for p in _prev if p not in _now]
        _new = [p for p in _now if p not in _prev]
        if _tam or _gone:
            _TEST_TAMPER[_sid] = "; ".join(os.path.basename(x) for x in (_tam + _gone)[:4])
        return {"tampered": _tam + _gone, "new": _new}

