"""Extracted from gama_harness (_bg_subs_notify) into gama_core.runtime.bg_subs_notify; live harness context resolved at call time."""


def _bg_subs_notify(harness, parent_sid, bg_id, r):
    """SUBAGENT_BG_AUTONOTIFY_V1: enqueue one steer message to parent when a background child ends."""
    h = harness
    _steer_put = h._steer_put
    _subagent_hist_add = h._subagent_hist_add
    time = h.time
    try:
        _ps = str(parent_sid or "").strip()
        if not _ps:
            return
        _ok = bool(isinstance(r, dict) and r.get("ok"))
        _say = str((r or {}).get("say") or "").strip()[:1200]
        _err = str((r or {}).get("err") or "").strip()[:300]
        _st = str((r or {}).get("status") or ("done" if _ok else "failed"))
        _msg = ("[subagent_bg %s] %s ok=%s%s" % (
            str(bg_id or ""), _st, str(_ok).lower(),
            ((": " + _say) if _say else ((": " + _err) if _err else ""))))
        try:
            _steer_put(_ps, _msg)
        except Exception:
            pass
        try:
            _subagent_hist_add({"sub_sid": str((r or {}).get("sub_sid") or ""), "id": str(bg_id or ""),
                                "parent_sid": _ps, "ts": time.time(), "ok": _ok, "status": _st,
                                "say": _say, "err": _err, "steps": (r or {}).get("steps"),
                                "ms": (r or {}).get("ms"), "engine": (r or {}).get("engine"),
                                "model": (r or {}).get("model"), "bg_id": str(bg_id or "")})
        except Exception:
            pass
    except Exception:
        pass

