"""Extracted from gama_harness (gama_nt_todo_write); live harness context resolved at call time."""


def _todo_env_flag(os_mod, name, default=""):
    try:
        env = getattr(os_mod, "environ", None)
        if env is None:
            return default
        return str(env.get(name, default) or default)
    except Exception:
        return default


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
    if not isinstance(args, dict):
        args = {}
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
    _strict = str(_todo_env_flag(os, "GAMA_TODO_STRICT", "0")).strip().lower() in ("1", "true", "on", "yes")
    try:
        _stale_s = float(_todo_env_flag(os, "GAMA_TODO_STALE_S", "3600") or 3600)
    except Exception:
        _stale_s = 3600.0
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
        _prev_items = list(_cur.get("items") or [])
        _prev_by_text = {}
        for _pit in _prev_items:
            if isinstance(_pit, dict) and _pit.get("text"):
                _pkey = " ".join(str(_pit.get("text") or "").strip().lower().split())
                if _pkey:
                    _prev_by_text[_pkey] = str(_pit.get("status") or "").strip().lower()
        _now = time.time()
        _prev_updated = _cur.get("updated")
        _age_s = None
        _stale = False
        if isinstance(_prev_updated, (int, float)):
            _age_s = max(0.0, float(_now) - float(_prev_updated))
            _stale = _age_s > _stale_s
        _items = list(_prev_items)
        _violations = []
        if _items_in:
            _new = []
            _seen = {}
            for _i, _it in enumerate(_items_in[:200]):
                _cf = ""
                if isinstance(_it, dict):
                    _raw_txt = _it.get("text")
                    if _raw_txt is None:
                        _raw_txt = _it.get("task")
                    if _raw_txt is None:
                        _raw_txt = _it.get("title")
                    _t = str(_raw_txt or "").strip()
                    _st = str(_it.get("status") or "todo").strip().lower()
                    # TODO_CONFIDENCE_V1 (jcode-style): opcionalni nivo pouzdanosti
                    _cf = str(_it.get("confidence") or "").strip().lower()
                    if _cf not in ("speculative", "plausible", "validated", "verified"):
                        _cf = ""
                else:
                    _t, _st = str(_it).strip(), "todo"
                if not _t:
                    _violations.append("empty item at index %d (no text after normalization)" % _i)
                    continue
                if _st not in ("todo", "doing", "done"):
                    _violations.append("invalid status '%s' for item %d normalized to todo" % (_st, _i))
                    _st = "todo"
                _norm = " ".join(_t[:500].strip().lower().split())
                if _norm in _seen:
                    _violations.append("duplicate todo text: %s" % _t[:120])
                else:
                    _seen[_norm] = _i
                _prev_st = _prev_by_text.get(_norm)
                if _prev_st == "done" and _st == "todo":
                    _violations.append("status regression done->todo: %s" % _t[:120])
                if _prev_st == "todo" and _st == "done":
                    _violations.append("done without doing: %s" % _t[:120])
                _rec = {"text": _t[:500], "status": _st, "i": _i}
                if _cf:
                    _rec["confidence"] = _cf
                _new.append(_rec)
            _doing = [x["text"] for x in _new if x["status"] == "doing"]
            _done_items = [x["text"] for x in _new if x["status"] == "done"]
            if len(_doing) > 1:
                _violations.append("multiple doing items (%d): %s" % (len(_doing), ", ".join(_doing[:3])[:160]))
            if _done_items and not _doing:
                _violations.append("done without doing: done items present but no doing item (%s)" %
                                   ", ".join(_done_items[:3])[:160])
            _items = _new
        if _strict and _violations:
            return {"ok": False, "sid": _sid, "items": _items,
                    "texts": [_x.get("text") for _x in _items],
                    "count": len(_items),
                    "done": sum(1 for _x in _items if _x.get("status") == "done"),
                    "path": _TODO_FILE, "warnings": [], "errors": list(_violations),
                    "err": "todo validation: %s" % "; ".join(_violations)[:200],
                    "updated": _prev_updated, "stale": bool(_stale), "age_s": _age_s}
        _warnings = list(_violations)
        _data[_sid] = {"items": _items, "ts": _nt_iso(), "updated": _now}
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
            "count": len(_items), "done": _done, "path": _TODO_FILE,
            "warnings": _warnings, "errors": [],
            "updated": _now, "stale": bool(_stale), "age_s": _age_s}
