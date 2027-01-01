"""Extracted from gama_harness (_ct_prune) into gama_core.storage.ct_prune; live harness context resolved at call time."""


def _ct_prune(harness):
    h = harness
    CHANGES_MAX = h.CHANGES_MAX
    _CT_IDX = h._CT_IDX
    _CT_ID_RE = h._CT_ID_RE
    _CT_INDEX_LOCK = h._CT_INDEX_LOCK
    _ct_base = h._ct_base
    _ct_index_load = h._ct_index_load
    _ct_index_maybe_save = h._ct_index_maybe_save
    _ct_shutil = h._ct_shutil
    os = h.os
    try:
        _items = sorted(_ct_index_load(), key=lambda x: float(x.get("ts") or 0))
        if len(_items) <= CHANGES_MAX:
            return
        _drop = _items[:-CHANGES_MAX]
        _keep = _items[-CHANGES_MAX:]
        for _it in _drop:
            _cid = str(_it.get("id") or "")
            if not _CT_ID_RE.match(_cid):
                continue
            _d = os.path.join(_ct_base(), _cid)
            try:
                _ct_shutil.rmtree(_d, ignore_errors=True)
            except Exception:
                pass
        with _CT_INDEX_LOCK:  # CHANGES_INDEX_CACHE_V1: prune does not force a full write
            _CT_IDX["items"] = _keep
            _CT_IDX["dirty"] = True
        _ct_index_maybe_save()
    except Exception:
        pass

