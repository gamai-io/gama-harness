"""Extracted from gama_harness (gama_nt3_ask_user); live harness context resolved at call time."""


def nt3_ask_user(harness, args):
    """NATIVE_TOOLS_3_V1: ask|reply|status over _asks.json (doesn't block server; waits only with wait:true)."""
    h = harness
    _NT3_ASKS = h._NT3_ASKS
    _NT3_ASKS_LOCK = h._NT3_ASKS_LOCK
    _NT3_ID_RE = h._NT3_ID_RE
    _NT3_MAX_ASKS = h._NT3_MAX_ASKS
    _nt3_ask_status = h._nt3_ask_status
    _nt3_load = h._nt3_load
    _nt3_save = h._nt3_save
    _nt3_sid = h._nt3_sid
    _re = h._re
    os = h.os
    stop_requested = h.stop_requested
    time = h.time
    _act = str(args.get("action") or "status").strip().lower()
    if _act not in ("ask", "reply", "status"):
        return {"ok": False, "err": "action must be ask|reply|status"}
    try:
        _to = int(args.get("timeout_s") or 300)
    except Exception:
        _to = 300
    _to = max(5, min(_to, 300))

    if _act == "ask":
        _q = str(args.get("question") or args.get("q") or "").strip()
        if not _q:
            return {"ok": False, "err": "question je obavezan"}
        _opts = args.get("options") or []
        if isinstance(_opts, str):
            _opts = [x.strip() for x in _re.split(r"[|\n]", _opts) if x.strip()]
        if not isinstance(_opts, list):
            _opts = []
        _opts = [str(x)[:200] for x in _opts][:12]
        _aid = str(args.get("ask_id") or "").strip()
        if not _NT3_ID_RE.match(_aid or ""):
            _aid = "ask-%s" % os.urandom(4).hex()
        _rec = {"ask_id": _aid, "question": _q[:2000], "options": _opts, "status": "pending",
                "answer": None, "ts": time.time(), "answered_ts": None, "timeout_s": _to,
                "sid": _nt3_sid(args)}
        with _NT3_ASKS_LOCK:
            _d = _nt3_load(_NT3_ASKS, {})
            _d[_aid] = _rec
            if len(_d) > _NT3_MAX_ASKS:
                _ord = sorted(_d.items(), key=lambda kv: float((kv[1] or {}).get("ts") or 0))
                for _k, _v in _ord[:max(0, len(_d) - _NT3_MAX_ASKS)]:
                    _d.pop(_k, None)
            _nt3_save(_NT3_ASKS, _d)
        _out = {"ok": True, "need_input": True, "ask_id": _aid, "question": _rec["question"],
                "options": _opts, "status": "pending", "timeout_s": _to}
        if not bool(args.get("wait")):
            return _out
        _deadline = time.time() + _to
        while time.time() < _deadline:
            try:
                if stop_requested(_nt3_sid(args) or None):
                    _out["stopped"] = True
                    break
            except Exception:
                pass
            time.sleep(0.4)
            with _NT3_ASKS_LOCK:
                _cur = (_nt3_load(_NT3_ASKS, {}) or {}).get(_aid) or {}
            if str(_cur.get("status")) == "answered":
                return {"ok": True, "need_input": False, "ask_id": _aid, "question": _rec["question"],
                        "answer": _cur.get("answer"), "status": "answered", "waited_s": int(time.time() - _rec["ts"])}
        with _NT3_ASKS_LOCK:
            _d = _nt3_load(_NT3_ASKS, {})
            _cur = _d.get(_aid) or _rec
            if str(_cur.get("status")) == "pending":
                _cur["status"] = "expired"
                _d[_aid] = _cur
                _nt3_save(_NT3_ASKS, _d)
        _out.update({"need_input": False, "status": str(_cur.get("status") or "expired"),
                     "waited_s": int(time.time() - _rec["ts"])})
        return _out

    if _act == "reply":
        _aid = str(args.get("ask_id") or args.get("id") or "").strip()
        if not _aid:
            return {"ok": False, "err": "ask_id je obavezan"}
        _ans = args.get("answer")
        if _ans is None:
            _ans = args.get("text") or ""
        with _NT3_ASKS_LOCK:
            _d = _nt3_load(_NT3_ASKS, {})
            _rec = _d.get(_aid)
            if not isinstance(_rec, dict):
                return {"ok": False, "err": "unknown ask_id: %s" % _aid}
            _rec["answer"] = _ans if isinstance(_ans, (dict, list)) else str(_ans)[:4000]
            _rec["status"] = "answered"
            _rec["answered_ts"] = time.time()
            _d[_aid] = _rec
            _nt3_save(_NT3_ASKS, _d)
        return {"ok": True, "ask_id": _aid, "status": "answered", "answer": _rec.get("answer")}

    # status
    _aid = str(args.get("ask_id") or args.get("id") or "").strip()
    with _NT3_ASKS_LOCK:
        _d = _nt3_load(_NT3_ASKS, {})
        if _aid:
            _rec = _d.get(_aid)
            if not isinstance(_rec, dict):
                return {"ok": False, "err": "unknown ask_id: %s" % _aid}
            _st = _nt3_ask_status(_rec)
            return {"ok": True, "ask_id": _aid, "status": _st, "question": _rec.get("question"),
                    "options": _rec.get("options") or [], "answer": _rec.get("answer"),
                    "ts": _rec.get("ts"), "answered_ts": _rec.get("answered_ts")}
        _items = []
        for _k, _v in (_d or {}).items():
            if not isinstance(_v, dict):
                continue
            _items.append({"ask_id": _k, "status": _nt3_ask_status(_v), "question": str(_v.get("question") or "")[:120],
                           "ts": _v.get("ts")})
        _items.sort(key=lambda x: float(x.get("ts") or 0), reverse=True)
        return {"ok": True, "count": len(_items), "pending": sum(1 for i in _items if i["status"] == "pending"),
                "asks": _items[:10]}


