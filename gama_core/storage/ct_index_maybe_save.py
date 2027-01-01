"""Extracted from gama_harness (_ct_index_maybe_save) into gama_core.storage.ct_index_maybe_save; live harness context resolved at call time."""


def _ct_index_maybe_save(harness, delay=1.5):
    """Debounce: write immediately if >delay has passed since the last write, otherwise timer."""
    h = harness
    _CT_IDX = h._CT_IDX
    _CT_INDEX_LOCK = h._CT_INDEX_LOCK
    _ct_index_flush = h._ct_index_flush
    _ct_index_write = h._ct_index_write
    threading = h.threading
    time = h.time
    with _CT_INDEX_LOCK:
        if not _CT_IDX["dirty"]:
            return
        if (time.time() - float(_CT_IDX["last_save"] or 0.0)) >= delay:
            _ct_index_write(_CT_IDX["items"])
            _CT_IDX["dirty"] = False
            _CT_IDX["last_save"] = time.time()
            return
        if _CT_IDX["timer"] is None:
            _t = threading.Timer(delay + 0.1, _ct_index_flush)
            _t.daemon = True
            _CT_IDX["timer"] = _t
            _t.start()

