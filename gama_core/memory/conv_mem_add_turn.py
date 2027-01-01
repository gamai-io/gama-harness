"""Extracted from gama_harness (_conv_mem_add_turn) into gama_core.memory.conv_mem_add_turn; live harness context resolved at call time."""


def _conv_mem_add_turn(harness, sid, utext, say, model=""):
    h = harness
    _CONV_MEM_FILE = h._CONV_MEM_FILE
    _CONV_MEM_LOCK = h._CONV_MEM_LOCK
    _CONV_MEM_SEQ = h._CONV_MEM_SEQ
    _CONV_MEM_TURNS = h._CONV_MEM_TURNS
    _conv_mem_clean = h._conv_mem_clean
    _conv_mem_enabled = h._conv_mem_enabled
    _conv_mem_ensure = h._conv_mem_ensure
    _conv_mem_key = h._conv_mem_key
    _conv_mem_skip_sid = h._conv_mem_skip_sid
    json = h.json
    os = h.os
    time = h.time
    try:
        if not _conv_mem_enabled():
            return
        _sid = str(sid or "")
        if _conv_mem_skip_sid(_sid):
            return
        _u = _conv_mem_clean(utext, 2000)
        _a = _conv_mem_clean(say, 2000)
        if not _a:
            return
        _conv_mem_ensure()
        _key = _conv_mem_key(_sid, _u or _a[:120])
        _now = time.time()
        with _CONV_MEM_LOCK:
            _old = _CONV_MEM_TURNS.get(_key) or {}
            _topic = _old.get("topic") or _conv_mem_clean(_u, 90)
            _CONV_MEM_SEQ[0] += 1
            _rec = {"key": _key, "sid": _sid, "ts": _now, "u": _u, "a": _a,
                    "topic": _topic, "model": str(model or _old.get("model") or "")[:80],
                    "seq": _CONV_MEM_SEQ[0]}
            _CONV_MEM_TURNS[_key] = _rec
            try:
                os.makedirs(os.path.dirname(_CONV_MEM_FILE) or ".", exist_ok=True)
                _newfile = not os.path.exists(_CONV_MEM_FILE)
                with open(_CONV_MEM_FILE, "a", encoding="utf-8") as _f:
                    _f.write(json.dumps(_rec, ensure_ascii=False) + "\n")
                if _newfile:
                    try:
                        os.chmod(_CONV_MEM_FILE, 0o600)
                    except Exception:
                        pass
            except Exception:
                pass
    except Exception:
        pass

