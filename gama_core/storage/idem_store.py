"""Extracted from gama_harness (_idem_store) into gama_core.storage.idem_store; live harness context resolved at call time."""


def _idem_store(harness, sid, tool, args, result):
    """Write ONLY a successful side-effect (so it is not sent twice after a crash)."""
    h = harness
    _IDEM_LOCK = h._IDEM_LOCK
    _IDEM_TOOLS = h._IDEM_TOOLS
    _idem_key = h._idem_key
    _idem_load = h._idem_load
    _idem_path = h._idem_path
    _undo_open_write = h._undo_open_write
    json = h.json
    log = h.log
    os = h.os
    time = h.time
    try:
        if str(tool) not in _IDEM_TOOLS or not isinstance(result, dict) or not result.get("ok"):
            return
        _k = _idem_key(sid, tool, args)
        if not _k:
            return
        with _IDEM_LOCK:
            _d = _idem_load(sid)
            _d[_k] = {"ts": int(time.time()), "tool": str(tool),
                      "summary": str(result.get("say") or result.get("msg") or result.get("id") or "")[:300]}
            _items = sorted(_d.items(), key=lambda kv: kv[1].get("ts", 0))[-50:]
            _d = dict(_items)
            _p = _idem_path(sid)
            if _p:
                _tmp = _p + ".tmp"
                _undo_open_write(_tmp, json.dumps(_d, ensure_ascii=False))
                os.replace(_tmp, _p)
    except Exception as _ie:
        try:
            log("IDEM store skip: %s" % str(_ie)[:90], "warn")
        except Exception:
            pass

