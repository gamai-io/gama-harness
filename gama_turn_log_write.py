"""Extracted from gama_harness (gama_turn_log_write); live harness context resolved at call time."""


def turn_log_write(harness, sid, out, wall_ms=0, model=""):
    """TURN_LOG_V1: strukturirani JSONL observability zapis po turnu (opt-in GAMA_TURN_LOG=1)."""
    h = harness
    DATA_DIR = h.DATA_DIR
    json = h.json
    os = h.os
    time = h.time
    try:
        if str(os.environ.get("GAMA_TURN_LOG", "0")).strip().lower() not in ("1", "true", "on", "yes"):
            return
        if not isinstance(out, dict):
            out = {}
        _path = str(os.environ.get("GAMA_TURN_LOG_PATH") or os.path.join(DATA_DIR, "out", "turns.jsonl"))
        try:
            os.makedirs(os.path.dirname(_path), exist_ok=True)
            if os.path.isfile(_path) and os.path.getsize(_path) > 20 * 1024 * 1024:
                try:
                    os.replace(_path, _path + ".1")
                except Exception:
                    pass
        except Exception:
            pass
        _tr = out.get("trajectory") or []
        _names = []
        for _t in _tr[:30]:
            if isinstance(_t, dict):
                _names.append(str(_t.get("tool") or _t.get("name") or ""))
        _rec = {
            "ts": round(time.time(), 3),
            "sid": str(sid or "")[:80],
            "ok": bool(out.get("ok")),
            "verified": bool(out.get("verified")),
            "gate": str(out.get("gate") or ""),
            "engine": str(out.get("engine") or ""),
            "status": str(out.get("status") or out.get("st") or ""),
            "steps": int(out.get("steps") or 0),
            "tool_calls": len(_tr),
            "tools": _names,
            "stopped": bool(out.get("stopped")),
            "timeout": bool(out.get("timeout") or out.get("cap_bound")),
            "busy": bool(out.get("busy")),
            "wall_ms": int(wall_ms or 0),
            "model": str(model or out.get("model") or "")[:120],
            "say_len": len(str(out.get("say") or "")),
            "request_id": str(out.get("request_id") or "")[:80],
        }
        _ts = out.get("tools_sent")
        try:
            _tsn = len(_ts) if isinstance(_ts, (list, tuple, set)) else int(_ts or 0)
        except Exception:
            _tsn = 0
        _sr = str(out.get("stop_reason") or "")
        if not _sr:
            if _rec["timeout"]:
                _sr = "timeout"
            elif _rec["stopped"]:
                _sr = "stopped"
            elif _rec["busy"]:
                _sr = "busy"
            elif _rec["ok"]:
                _sr = "done"
            else:
                _sr = "error"
        _rec["route"] = str(out.get("route") or out.get("mode") or "")[:80]
        _rec["tools_sent"] = _tsn
        _rec["stop_reason"] = _sr[:80]
        _u = out.get("usage") or {}
        if isinstance(_u, dict) and _u:
            _rec["usage"] = {k: _u.get(k) for k in ("prompt_tokens", "completion_tokens", "total_tokens", "cost_usd", "tokens") if _u.get(k) is not None}
        _tok = _u.get("total_tokens") if isinstance(_u, dict) else None
        if _tok is None and isinstance(_u, dict):
            _tok = _u.get("tokens")
        if _tok is None and isinstance(_u, dict) and (_u.get("prompt_tokens") is not None or _u.get("completion_tokens") is not None):
            try:
                _tok = int(_u.get("prompt_tokens") or 0) + int(_u.get("completion_tokens") or 0)
            except Exception:
                _tok = None
        _rec["tokens"] = _tok
        with open(_path, "a", encoding="utf-8") as _fh:
            _fh.write(json.dumps(_rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


