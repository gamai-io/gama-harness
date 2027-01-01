"""Extracted from gama_harness (_undo_persist_add) into gama_core.storage.undo_persist_add; live harness context resolved at call time."""


def _undo_persist_add(harness, sid, path, before, after=None):
    """UNDO_PERSIST_V2 (2026-12-01): do not truncate SILENTLY; oversized record is marked (undo refuses).

    Before: `before[:200000]` + no `after` -> after restart `/undo_edit` wrote
    truncated content over the whole file (data loss) and returned ok:true.
    """
    h = harness
    _UNDO_MAX_CHARS = h._UNDO_MAX_CHARS
    _undo_file = h._undo_file
    _undo_open_write = h._undo_open_write
    json = h.json
    os = h.os
    time = h.time
    try:
        _fp = _undo_file(sid)
        _items = []
        if os.path.isfile(_fp):
            try:
                _items = json.load(open(_fp, "r", encoding="utf-8")) or []
            except Exception:
                _items = []
        _b = str(before if before is not None else "")
        _rec = {"path": str(path), "before": _b[:_UNDO_MAX_CHARS], "ts": time.time()}
        if len(_b) > _UNDO_MAX_CHARS:
            _rec["truncated"] = True
            _rec["size"] = len(_b)
        if after is not None:
            _a = str(after)
            _rec["after"] = _a[:_UNDO_MAX_CHARS]
            if len(_a) > _UNDO_MAX_CHARS:
                _rec["truncated"] = True
                _rec["size"] = len(_a)
        _items.append(_rec)
        _items = _items[-20:]
        _undo_open_write(_fp, json.dumps(_items, ensure_ascii=False))
    except Exception:
        pass

