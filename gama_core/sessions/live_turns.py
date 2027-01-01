"""Extracted from gama_harness (gama_live_turns); live harness context resolved at call time."""


def live_begin(harness, sid, user=""):
    h = harness
    _LIVE_LOCK = h._LIVE_LOCK
    _LIVE_TURNS = h._LIVE_TURNS
    time = h.time
    try:
        _s = str(sid or "").strip()
        if not _s:
            return
        with _LIVE_LOCK:
            _LIVE_TURNS[_s] = {"user": str(user or "")[:400], "partial": "", "partial_chunks": [], "seq": 0,
                               "started": time.time(), "updated": time.time(),
                               "tools": [], "notes": [], "phase": "thinking", "status_text": "",
                               "step": 0, "max_steps": 0}
            if len(_LIVE_TURNS) > 400:
                _old = sorted(_LIVE_TURNS.items(), key=lambda kv: float(kv[1].get("updated") or 0))[:80]
                for _k, _ in _old:
                    _LIVE_TURNS.pop(_k, None)
    except Exception:
        pass


def live_append(harness, sid, text):
    h = harness
    _LIVE_LOCK = h._LIVE_LOCK
    _LIVE_TURNS = h._LIVE_TURNS
    _turn_gen_ok = h._turn_gen_ok
    time = h.time
    try:
        _s = str(sid or "").strip()
        if not _s:
            return
        if not _turn_gen_ok(_s):
            return
        with _LIVE_LOCK:
            _r = _LIVE_TURNS.get(_s)
            if not isinstance(_r, dict):
                return
            _t = str(text or "")
            if _t:
                _ch = _r.get("partial_chunks")
                if not isinstance(_ch, list):
                    _ch = [str(_r.get("partial") or "")] if _r.get("partial") else []
                    _r["partial_chunks"] = _ch
                _ch.append(_t)
                _tl = 0
                try:
                    _tl = sum(len(x) for x in _ch)
                except Exception:
                    _tl = 0
                while len(_ch) > 2 and _tl > 200000:  # LIVE_APPEND_O1_V1: trim oldest chunks amortized
                    _rem = _ch.pop(0)
                    _tl -= len(_rem)
                _r["seq"] = int(_r.get("seq") or 0) + 1
            _r["updated"] = time.time()
    except Exception:
        pass


def live_clear(harness, sid):
    h = harness
    _LIVE_LOCK = h._LIVE_LOCK
    _LIVE_TURNS = h._LIVE_TURNS
    time = h.time
    try:
        _s = str(sid or "").strip()
        with _LIVE_LOCK:
            _r = _LIVE_TURNS.get(_s)
            if isinstance(_r, dict):
                _r["partial"] = ""
                _r["partial_chunks"] = []
                _r["seq"] = int(_r.get("seq") or 0) + 1
                _r["updated"] = time.time()
    except Exception:
        pass


def live_get(harness, sid):
    h = harness
    HIST_REASON_MAX = h.HIST_REASON_MAX
    _LIVE_LOCK = h._LIVE_LOCK
    _LIVE_TURNS = h._LIVE_TURNS
    _turn_reason_get = h._turn_reason_get
    time = h.time
    try:
        _s = str(sid or "").strip()
        with _LIVE_LOCK:
            _r = _LIVE_TURNS.get(_s)
            if not isinstance(_r, dict):
                return None
            if time.time() - float(_r.get("updated") or 0) > 900:
                _LIVE_TURNS.pop(_s, None)
                return None
            _started = _r.get("started") or time.time()
            _pch = _r.get("partial_chunks")
            _ptxt = ("".join(str(x) for x in _pch) if isinstance(_pch, list) else str(_r.get("partial") or ""))[-200000:]
            _out = {"user": _r.get("user") or "", "partial": _ptxt,
                    "seq": int(_r.get("seq") or 0), "started": _started,
                    "notes": list(_r.get("notes") or [])[-24:],
                    "tools": list(_r.get("tools") or [])[-20:],
                    "phase": str(_r.get("phase") or "thinking"),
                    "status": str(_r.get("status_text") or ""),
                    "step": int(_r.get("step") or 0),
                    "max_steps": int(_r.get("max_steps") or 0),
                    "model": str(_r.get("model") or ""),
                    "elapsed_s": round(max(0.0, time.time() - float(_started or time.time())), 1)}
            try:
                _out["reasoning"] = _turn_reason_get(_s)[:HIST_REASON_MAX]
            except Exception:
                _out["reasoning"] = ""
            return _out
    except Exception:
        return None


def live_track_model(harness, sid, model):
    h = harness
    _LIVE_LOCK = h._LIVE_LOCK
    _LIVE_TURNS = h._LIVE_TURNS
    _turn_gen_ok = h._turn_gen_ok
    time = h.time
    try:
        if sid and not _turn_gen_ok(sid):
            return
        with _LIVE_LOCK:
            _r = _LIVE_TURNS.get(str(sid or "").strip())
            if isinstance(_r, dict) and model:
                _r["model"] = str(model)[:120]
                _r["updated"] = time.time()
    except Exception:
        pass


def live_track_phase(harness, sid, phase):
    h = harness
    _LIVE_LOCK = h._LIVE_LOCK
    _LIVE_TURNS = h._LIVE_TURNS
    _turn_gen_ok = h._turn_gen_ok
    time = h.time
    try:
        if sid and not _turn_gen_ok(sid):
            return
        with _LIVE_LOCK:
            _r = _LIVE_TURNS.get(str(sid or "").strip())
            if isinstance(_r, dict) and phase:
                _r["phase"] = str(phase)[:32]
                _r["updated"] = time.time()
    except Exception:
        pass


def live_track_status(harness, sid, text, step=0, max_steps=0):
    h = harness
    _LIVE_LOCK = h._LIVE_LOCK
    _LIVE_TURNS = h._LIVE_TURNS
    _turn_gen_ok = h._turn_gen_ok
    time = h.time
    try:
        if sid and not _turn_gen_ok(sid):
            return
        with _LIVE_LOCK:
            _r = _LIVE_TURNS.get(str(sid or "").strip())
            if isinstance(_r, dict):
                _r["status_text"] = str(text or "")[:200]
                if step:
                    _r["step"] = int(step)
                if max_steps:
                    _r["max_steps"] = int(max_steps)
                _r["updated"] = time.time()
    except Exception:
        pass


def live_track_tool_call(harness, sid, name, args=None, preview="", tid=""):
    h = harness
    _LIVE_LOCK = h._LIVE_LOCK
    _LIVE_TURNS = h._LIVE_TURNS
    _turn_gen_ok = h._turn_gen_ok
    time = h.time
    try:
        if sid and not _turn_gen_ok(sid):
            return
        with _LIVE_LOCK:
            _r = _LIVE_TURNS.get(str(sid or "").strip())
            if not isinstance(_r, dict):
                return
            _arr = _r.setdefault("tools", [])
            if not isinstance(_arr, list):
                _arr = []
                _r["tools"] = _arr
            _rec = {"tool": str(name or "tool")[:80], "args": args if isinstance(args, dict) else {"_": str(args or "")[:200]},
                    "preview": str(preview or "")[:200], "ts": float(time.time())}
            if tid:
                _rec["id"] = str(tid)
            _arr.append(_rec)
            if len(_arr) > 40:
                del _arr[:-40]
            _r["updated"] = time.time()
    except Exception:
        pass


def live_track_tool_result(harness, sid, name, ok, ms, text, tid=""):
    h = harness
    _LIVE_LOCK = h._LIVE_LOCK
    _LIVE_TURNS = h._LIVE_TURNS
    _turn_gen_ok = h._turn_gen_ok
    time = h.time
    try:
        if sid and not _turn_gen_ok(sid):
            return
        with _LIVE_LOCK:
            _r = _LIVE_TURNS.get(str(sid or "").strip())
            if not isinstance(_r, dict):
                return
            _arr = _r.setdefault("tools", [])
            if not isinstance(_arr, list):
                _arr = []
                _r["tools"] = _arr
            _pick = None
            for _t in reversed(_arr):
                if not isinstance(_t, dict):
                    continue
                if tid and str(_t.get("id") or "") == str(tid):
                    _pick = _t
                    break
                if str(_t.get("tool") or "") == str(name or "") and "ok" not in _t:
                    _pick = _t
                    break
            if _pick is None:
                _pick = {"tool": str(name or "tool")[:80], "args": {}, "preview": "", "ts": float(time.time())}
                _arr.append(_pick)
            _pick["ok"] = bool(ok)
            _pick["ms"] = int(ms or 0)
            _pick["text"] = str(text or "")[:600]
            if tid:
                _pick["id"] = str(tid)
            if len(_arr) > 40:
                del _arr[:-40]
            _r["updated"] = time.time()
    except Exception:
        pass


def live_end(harness, sid):
    h = harness
    _LIVE_LOCK = h._LIVE_LOCK
    _LIVE_TURNS = h._LIVE_TURNS
    try:
        with _LIVE_LOCK:
            _LIVE_TURNS.pop(str(sid or "").strip(), None)
    except Exception:
        pass


