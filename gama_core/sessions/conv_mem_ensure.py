"""Extracted from gama_harness (gama_conv_mem_ensure); live harness context resolved at call time."""


def conv_mem_ensure(harness):
    h = harness
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    SESS_META = h.SESS_META
    _CONV_MEM_FILE = h._CONV_MEM_FILE
    _CONV_MEM_LOADED = h._CONV_MEM_LOADED
    _CONV_MEM_LOCK = h._CONV_MEM_LOCK
    _CONV_MEM_SEQ = h._CONV_MEM_SEQ
    _CONV_MEM_TURNS = h._CONV_MEM_TURNS
    _conv_mem_clean = h._conv_mem_clean
    _conv_mem_key = h._conv_mem_key
    _conv_mem_rewrite_locked = h._conv_mem_rewrite_locked
    _conv_mem_skip_sid = h._conv_mem_skip_sid
    json = h.json
    os = h.os
    time = h.time
    if _CONV_MEM_LOADED[0]:
        return
    with _CONV_MEM_LOCK:
        if _CONV_MEM_LOADED[0]:
            return
        _turns = {}
        _seq = 0
        _had_file = os.path.isfile(_CONV_MEM_FILE)
        if _had_file:
            try:
                with open(_CONV_MEM_FILE, "r", encoding="utf-8", errors="replace") as _f:
                    for _ln in _f:
                        _ln = _ln.strip()
                        if not _ln:
                            continue
                        try:
                            _e = json.loads(_ln)
                        except Exception:
                            continue
                        if not isinstance(_e, dict):
                            continue
                        _sid = str(_e.get("sid") or "")
                        if not _sid or _conv_mem_skip_sid(_sid):
                            continue
                        _u = _conv_mem_clean(_e.get("u"), 2000)
                        _a = _conv_mem_clean(_e.get("a"), 2000)
                        if not _a:
                            continue
                        _key = str(_e.get("key") or _conv_mem_key(_sid, _u))
                        _seq += 1
                        _ts = float(_e.get("ts") or 0) or time.time()
                        if _ts > 1e12:
                            _ts = _ts / 1000.0
                        _turns[_key] = {"key": _key, "sid": _sid, "ts": _ts, "u": _u, "a": _a,
                                        "topic": _conv_mem_clean(_e.get("topic"), 100),
                                        "model": str(_e.get("model") or "")[:80], "seq": _seq}
            except Exception:
                pass
        # Seed from in-memory sessions (covers conversations that existed before this feature).
        _added = 0
        try:
            with SESSIONS_LOCK:
                _snap = [(str(k), list(v)) for k, v in SESSIONS.items()]
        except Exception:
            _snap = []
        for _sid, _msgs in _snap:
            if _conv_mem_skip_sid(_sid):
                continue
            _meta = SESS_META.get(_sid) if isinstance(SESS_META, dict) else None
            _mts = float((_meta or {}).get("ts") or 0) or 0.0
            if _mts > 1e12:
                _mts = _mts / 1000.0
            _topic = ""
            _pu = ""
            for _m in (_msgs or []):
                if not isinstance(_m, dict):
                    continue
                _role = str(_m.get("role") or "")
                _c = _m.get("content") or ""
                if isinstance(_c, list):
                    _c = " ".join(str((x or {}).get("text") or "") for x in _c if isinstance(x, dict))
                _c = str(_c or "")
                if _role == "user":
                    _pu = _c
                    if not _topic:
                        _topic = _conv_mem_clean(_c, 90)
                elif _role == "assistant" and _pu:
                    _u = _conv_mem_clean(_pu, 2000)
                    _a = _conv_mem_clean(_c, 2000)
                    _pu = ""
                    if not _a:
                        continue
                    _key = _conv_mem_key(_sid, _u)
                    if _key in _turns:
                        continue
                    _seq += 1
                    _ts = float(_m.get("ts") or _mts or 0) or time.time()
                    if _ts > 1e12:
                        _ts = _ts / 1000.0
                    _turns[_key] = {"key": _key, "sid": _sid, "ts": _ts, "u": _u, "a": _a,
                                    "topic": _topic, "model": str(_m.get("model") or "")[:80], "seq": _seq}
                    _added += 1
        _CONV_MEM_TURNS.clear()
        _CONV_MEM_TURNS.update(_turns)
        _CONV_MEM_SEQ[0] = _seq
        _CONV_MEM_LOADED[0] = True
        if _added or (not _had_file and _turns):
            _conv_mem_rewrite_locked()


