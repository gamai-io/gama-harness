"""Extracted from gama_harness (_ct_index_flush) into gama_core.storage.ct_index_flush; live harness context resolved at call time."""


def _ct_index_flush(harness):
    """Always write if there are changes (rewind/changes must see the latest)."""
    h = harness
    _CT_IDX = h._CT_IDX
    _CT_INDEX_LOCK = h._CT_INDEX_LOCK
    _ct_index_write = h._ct_index_write
    time = h.time
    with _CT_INDEX_LOCK:
        _CT_IDX["timer"] = None
        if not _CT_IDX["dirty"] or _CT_IDX["items"] is None:
            return True
        _ok = _ct_index_write(_CT_IDX["items"])
        if _ok:
            _CT_IDX["dirty"] = False
            _CT_IDX["last_save"] = time.time()
        return _ok

