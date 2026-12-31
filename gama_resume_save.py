"""Extracted from gama_harness (gama_resume_save); live harness context resolved at call time."""


def resume_save(harness, sid, text, out):
    """RESUME_STATE_V1 (2026-11-28): remember state for resuming per step (not just text)."""
    h = harness
    _RESUME_DIR = h._RESUME_DIR
    _resume_sid_lock = h._resume_sid_lock
    _safe_sid = h._safe_sid
    json = h.json
    os = h.os
    threading = h.threading
    time = h.time
    try:
        if not sid or not isinstance(out, dict):
            return
        _tr = [t for t in (out.get("trajectory") or []) if isinstance(t, dict)]
        _failed = [t for t in _tr if not t.get("ok")]
        if (not _failed) and (str(out.get("status") or "") in ("partial", "failed")):
            _oksteps = [t for t in _tr if t.get("ok")]
            if _oksteps:
                _failed = [_oksteps[-1]]
        _rec = {
            "ts": int(time.time()), "text": str(text or "")[:4000],
            "ok": bool(out.get("ok")), "status": str(out.get("status") or ""),
            "steps": int(out.get("steps") or 0),
            "engine": str(out.get("engine") or out.get("fastpath") or ""),
            "say": str(out.get("say") or "")[:2000],
            "todo": [{"tool": str(t.get("tool")), "args": str(t.get("args"))[:300]} for t in _failed[-5:]],
            "done": [{"tool": str(t.get("tool")), "ok": bool(t.get("ok"))} for t in _tr[-10:]],
            "note": "resume: nastavi od neuspjelih koraka, ne ponavljaj uspjesne",
        }
        os.makedirs(_RESUME_DIR, mode=0o700, exist_ok=True)
        try:
            os.chmod(_RESUME_DIR, 0o700)
        except Exception:
            pass
        _pth = os.path.join(_RESUME_DIR, "%s.json" % _safe_sid(sid)[:80])
        with _resume_sid_lock(sid):  # RESUME_RUNS_LOCK_V1: per-sid, ne globalno
            _tmp = "%s.%d.%d.tmp" % (_pth, os.getpid(), threading.get_ident())
            try:
                with open(_tmp, "w", encoding="utf-8") as f:
                    json.dump(_rec, f, ensure_ascii=False)
                os.replace(_tmp, _pth)
            finally:
                try:
                    if os.path.exists(_tmp):
                        os.remove(_tmp)
                except Exception:
                    pass
        return _rec
    except Exception:
        return None


