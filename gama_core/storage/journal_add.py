"""Extracted from gama_harness (_journal_add) into gama_core.storage.journal_add; live harness context resolved at call time."""


def _journal_add(harness, path, before, after):
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _EDIT_JOURNAL = h._EDIT_JOURNAL
    _undo_persist_add = h._undo_persist_add
    time = h.time
    try:
        _jsid = str(_CUR_SID_V.get() or "")
        with _EDIT_JOURNAL.lock:
            _EDIT_JOURNAL.items.append({"path": str(path), "before": before, "after": after,
                                        "ts": time.time(), "sid": _jsid})
            if len(_EDIT_JOURNAL.items) > 80:
                del _EDIT_JOURNAL.items[:len(_EDIT_JOURNAL.items) - 80]
            _undo_persist_add(_jsid, path, before, after)
    except Exception:
        pass

