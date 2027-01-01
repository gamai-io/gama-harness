"""Extracted from gama_harness (_working_set) into gama_core.sessions.working_set; live harness context resolved at call time."""


def _working_set(harness, sid):
    """WORKING_SET_V1: structured task state (files, test, todo, pending)."""
    h = harness
    _EDIT_JOURNAL = h._EDIT_JOURNAL
    _LAST_TEST = h._LAST_TEST
    _LAST_TEST_LOCK = h._LAST_TEST_LOCK
    _PENDING_EDITS = h._PENDING_EDITS
    _PENDING_LOCK = h._PENDING_LOCK
    _todo_read = h._todo_read
    os = h.os
    try:
        _sid = str(sid or "")
        _lines = []
        with _EDIT_JOURNAL.lock:
            _files = []
            for _x in (_EDIT_JOURNAL.items or []):
                if _sid and str(_x.get("sid") or "") not in ("", _sid):
                    continue
                _p = str(_x.get("path") or "")
                if _p and _p not in _files:
                    _files.append(_p)
        if _files:
            _lines.append("Izmijenjeni fajlovi: " + ", ".join(os.path.basename(x) for x in _files[-8:]))
        try:
            with _LAST_TEST_LOCK:
                _lt = _LAST_TEST.get(_sid)
            if _lt:
                _lines.append("Zadnji test: %s -> %s (rc=%s)" % (_lt.get("cmd"), "PASS" if _lt.get("ok") else "FAIL", _lt.get("rc")))
        except Exception:
            pass
        try:
            _td = _todo_read(_sid).get("items") or []
            if _td:
                _lines.append("Todo: " + "; ".join("%s%s" % ("[x] " if x.get("done") else "[ ] ", str(x.get("text") or "")[:60]) for x in _td[:8]))
        except Exception:
            pass
        try:
            with _PENDING_LOCK:
                _pend = [v.get("path") for v in _PENDING_EDITS.values() if v.get("sid") == _sid]
            if _pend:
                _lines.append("Ceka odobrenje: " + ", ".join(os.path.basename(str(x)) for x in _pend[:5]))
        except Exception:
            pass
        return "\n".join(_lines)
    except Exception:
        return ""

