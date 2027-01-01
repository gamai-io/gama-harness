"""Extracted from gama_harness (_todo_write) into gama_core.sessions.todo_write; live harness context resolved at call time."""


def _todo_write(harness, sid, items):
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _TODOS_DIR = h._TODOS_DIR
    _TODO_API_LOCK = h._TODO_API_LOCK
    _pv_set_steps = h._pv_set_steps
    _todo_item_norm = h._todo_item_norm
    _todo_path = h._todo_path
    _todo_sid_safe = h._todo_sid_safe
    json = h.json
    os = h.os
    threading = h.threading
    time = h.time
    _ss = _todo_sid_safe(sid)
    if not _ss:
        return {"ok": False, "err": "sid is required"}
    if not isinstance(items, list):
        return {"ok": False, "err": "items must be a list"}
    _items = []
    for _it in items[:200]:
        _n = _todo_item_norm(_it)
        if _n:
            _items.append(_n)
    _fp = _todo_path(_ss)
    try:
        os.makedirs(_TODOS_DIR, exist_ok=True)
        with _TODO_API_LOCK:
            _tmp = _fp + ".tmp.%d.%d" % (os.getpid(), threading.get_ident())
            with open(_tmp, "w", encoding="utf-8") as _f:
                json.dump({"sid": _ss, "items": _items, "updated": int(time.time())},
                          _f, ensure_ascii=False, indent=1)
            try:
                os.chmod(_tmp, 0o600)
            except Exception:
                pass
            os.replace(_tmp, _fp)
    except Exception as _e:
        return {"ok": False, "err": "todos write: %s" % str(_e)[:150]}
    try:  # TODO_WRITE_IS_PLAN_V1 (2026-11-29): todo_write is a plan -> plan-verify checks it.
        _pv_set_steps(_ss or (_CUR_SID_V.get() or ""),
                      [str(_x.get("text") or "") for _x in _items if _x.get("text")])
    except Exception:
        pass
    return {"ok": True, "sid": _ss, "items": _items, "count": len(_items),
            "done": sum(1 for _x in _items if _x.get("done")), "path": _fp}

