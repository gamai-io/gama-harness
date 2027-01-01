"""Extracted from gama_harness (gama_nt_todo_write); live harness context resolved at call time."""


def nt_todo_write(harness, args):
    """NATIVE_TOOLS_2_V1: perzistentna lista zadataka po sid-u (session state)."""
    h = harness
    _TODO_FILE = h._TODO_FILE
    _TODO_LOCK = h._TODO_LOCK
    _cur_sid_now = h._cur_sid_now
    _nt_iso = h._nt_iso
    _todo_write = h._todo_write
    json = h.json
    os = h.os
    time = h.time
    _sid = str(args.get("sid") or "").strip()
    if not _sid:
        try:
            _sid = str(_cur_sid_now() or "")
        except Exception:
            _sid = ""
    _sid = (_sid or "default")[:120]
    _raw = args.get("items")
    if _raw is None:
        _raw = args.get("text")
    _items_in = []
    if isinstance(_raw, list):
        _items_in = _raw
    elif isinstance(_raw, str) and _raw.strip():
        _items_in = [_raw]
    with _TODO_LOCK:
        _data = {}
        try:
            if os.path.exists(_TODO_FILE):
                with open(_TODO_FILE, "r", encoding="utf-8") as _f:
                    _data = json.load(_f) or {}
        except Exception:
            _data = {}
        if not isinstance(_data, dict):
            _data = {}
        _cur = _data.get(_sid) if isinstance(_data.get(_sid), dict) else {}
        _items = list(_cur.get("items") or [])
        if _items_in:
            _new = []
            for _i, _it in enumerate(_items_in[:200]):
                _cf = ""
                if isinstance(_it, dict):
                    _t = str(_it.get("text") or _it.get("task") or _it.get("title") or "").strip()
                    _st = str(_it.get("status") or "todo").strip().lower()
                    # TODO_CONFIDENCE_V1 (jcode-style): opcionalni nivo pouzdanosti
                    _cf = str(_it.get("confidence") or "").strip().lower()
                    if _cf not in ("speculative", "plausible", "validated", "verified"):
                        _cf = ""
                else:
                    _t, _st = str(_it).strip(), "todo"
                if not _t:
                    continue
                if _st not in ("todo", "doing", "done"):
                    _st = "todo"
                _rec = {"text": _t[:500], "status": _st, "i": _i}
                if _cf:
                    _rec["confidence"] = _cf
                _new.append(_rec)
            _items = _new
        _data[_sid] = {"items": _items, "ts": _nt_iso(), "updated": time.time()}
        try:
            _tmp = _TODO_FILE + ".tmp"
            with open(_tmp, "w", encoding="utf-8") as _f:
                json.dump(_data, _f, ensure_ascii=False, indent=1)
            os.replace(_tmp, _TODO_FILE)
        except Exception as _e:
            return {"ok": False, "err": "todo_write: %s" % str(_e)[:150]}
    try:  # TODO_SYNC_V1: keep session todo store (_todos/<sid>.json) in sync for prompt injection
        _todo_write(_sid, [{"text": _x.get("text"), "status": _x.get("status"), "done": _x.get("status") == "done"}
                           for _x in _items])
    except Exception:
        pass
    _done = sum(1 for _x in _items if _x.get("status") == "done")
    return {"ok": True, "sid": _sid, "items": _items,
            "texts": [_x.get("text") for _x in _items],
            "count": len(_items), "done": _done, "path": _TODO_FILE}


