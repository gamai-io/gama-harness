"""Extracted from gama_harness (_ct_list) into gama_core.storage.ct_list; live harness context resolved at call time."""


def _ct_list(harness, limit=20, token=""):
    h = harness
    _CHANGES_LOCK = h._CHANGES_LOCK
    _ct_index_load = h._ct_index_load
    _ct_iso = h._ct_iso
    _sid_owner_hash = h._sid_owner_hash
    try:
        _lim = max(1, min(100, int(limit or 20)))
    except Exception:
        _lim = 20
    with _CHANGES_LOCK:
        _items = _ct_index_load()
    _items = sorted(_items, key=lambda x: float(x.get("ts") or 0), reverse=True)
    _out = []
    for _it in _items[:_lim]:
        _own = str(_it.get("owner") or "")
        if token and _own and _sid_owner_hash(token, _it.get("sid")) != _own:
            continue
        _fp = [str((f or {}).get("path") or "") for f in (_it.get("files") or [])]
        _out.append({"id": _it.get("id"), "ts": _it.get("ts"),
                     "ts_iso": _it.get("ts_iso") or _ct_iso(_it.get("ts")),
                     "sid": _it.get("sid"), "tool": _it.get("tool"), "status": _it.get("status"),
                     "request_id": _it.get("request_id"), "changed": _it.get("changed"),
                     "n_files": _it.get("n_files") or len(_fp), "files": _fp[:20]})
    return {"ok": True, "count": len(_items), "changes": _out}

