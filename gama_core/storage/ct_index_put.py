"""Extracted from gama_harness (_ct_index_put) into gama_core.storage.ct_index_put; live harness context resolved at call time."""


def _ct_index_put(harness, man):
    h = harness
    _CT_IDX = h._CT_IDX
    _CT_INDEX_LOCK = h._CT_INDEX_LOCK
    _ct_index_load = h._ct_index_load
    _ct_index_maybe_save = h._ct_index_maybe_save
    _ct_iso = h._ct_iso
    _cid = str((man or {}).get("id") or "")
    if not _cid:
        return
    _items = _ct_index_load()
    _files = []
    for _f in (man.get("files") or []):
        if isinstance(_f, dict) and _f.get("path"):
            _files.append({k: _f.get(k) for k in ("path", "existed", "before_sha", "after_sha",
                                                  "before_path", "after_path", "size_before", "size_after",
                                                  "too_big", "before_error")})
    _rec = {"id": _cid, "ts": man.get("ts"), "ts_iso": man.get("ts_iso") or _ct_iso(man.get("ts")),
            "sid": man.get("sid") or "", "tool": man.get("tool") or "",
            "request_id": man.get("request_id"), "status": man.get("status") or "pending",
            "changed": man.get("changed"), "n_files": len(_files), "files": _files}
    _out, _seen = [], False
    for _it in _items:
        if str(_it.get("id")) == _cid:
            _out.append(_rec)
            _seen = True
        else:
            _out.append(_it)
    if not _seen:
        _out.append(_rec)
    with _CT_INDEX_LOCK:
        _CT_IDX["items"] = _out
        _CT_IDX["dirty"] = True
        _ct_index_maybe_save()

