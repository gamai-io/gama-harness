"""Extracted from gama_harness (_nt4_session_send) into gama_core.tools.nt4_session_send; live harness context resolved at call time."""


def _nt4_session_send(harness, args):
    """NATIVE_TOOLS_4_V1: queue|append|interrupt (per-sid)."""
    h = harness
    _NT4_INBOX = h._NT4_INBOX
    _NT4_LCK = h._NT4_LCK
    _clear_gw_cache = h._clear_gw_cache
    _nt4_json_load = h._nt4_json_load
    _nt4_json_save = h._nt4_json_save
    _sess_deque = h._sess_deque
    _sess_persist = h._sess_persist
    _stop_file = h._stop_file
    os = h.os
    time = h.time
    _sid = str(args.get("sid") or "default").strip()[:80] or "default"
    _text = str(args.get("text") or "")
    _mode = str(args.get("mode") or "queue").strip().lower()
    if not _text:
        return {"ok": False, "err": "text is required"}
    if _mode not in ("queue", "append", "interrupt"):
        return {"ok": False, "err": "mode must be queue|append|interrupt"}
    _text = _text[:20000]
    try:
        if _mode == "queue":
            with _NT4_LCK["inbox"]:
                _d = _nt4_json_load(_NT4_INBOX, {})
                if not isinstance(_d, dict):
                    _d = {}
                _q = _d.get(_sid)
                if not isinstance(_q, list):
                    _q = []
                _q.append({"text": _text, "ts": int(time.time())})
                _d[_sid] = _q[-100:]
                if not _nt4_json_save(_NT4_INBOX, _d, 0o600):
                    return {"ok": False, "err": "cannot write _session_inbox.json"}
                _n = len(_d[_sid])
            _clear_gw_cache()
            return {"ok": True, "sid": _sid, "mode": _mode, "queued": True, "count": _n}
        if _mode == "append":
            _d = _sess_deque(_sid)
            _d.append({"role": "user", "content": _text})
            _n = len(_d)
            _sess_persist()
            _clear_gw_cache()
            return {"ok": True, "sid": _sid, "mode": _mode, "appended": True, "count": _n}
        _sf = _stop_file(_sid)
        with open(_sf, "w", encoding="utf-8") as _f:
            _f.write(str(int(time.time())))
        _clear_gw_cache()
        return {"ok": True, "sid": _sid, "mode": _mode, "interrupted": True, "stop_file": os.path.basename(_sf)}
    except Exception as _e:
        return {"ok": False, "err": "session_send: %s" % str(_e)[:180]}

