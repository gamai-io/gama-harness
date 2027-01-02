"""Extracted from gama_harness (_todo_read) into gama_core.sessions.todo_read; live harness context resolved at call time."""


def _todo_read(harness, sid):
    h = harness
    _TODO_API_LOCK = h._TODO_API_LOCK
    _todo_item_norm = h._todo_item_norm
    _todo_path = h._todo_path
    _todo_sid_safe = h._todo_sid_safe
    json = h.json
    os = h.os
    _ss = _todo_sid_safe(sid)
    if not _ss:
        return {"ok": False, "err": "sid is required"}
    _fp = _todo_path(_ss)
    _items = []
    _exists = False
    _updated = None
    try:
        with _TODO_API_LOCK:
            if os.path.exists(_fp):
                _exists = True
                with open(_fp, encoding="utf-8") as _f:
                    _d = json.load(_f) or {}
                if isinstance(_d, dict):
                    _updated = _d.get("updated")
                    if _updated is None:
                        _updated = _d.get("ts")
                _raw = _d.get("items") if isinstance(_d, dict) else _d
                if isinstance(_raw, list):
                    for _it in _raw[:200]:
                        _n = _todo_item_norm(_it)
                        if _n:
                            _items.append(_n)
    except Exception as _e:
        return {"ok": False, "err": "todos read: %s" % str(_e)[:150]}
    _res = {"ok": True, "sid": _ss, "items": _items, "count": len(_items),
            "done": sum(1 for _x in _items if _x.get("done"))}
    if _exists:
        _res["updated"] = _updated
    return _res
