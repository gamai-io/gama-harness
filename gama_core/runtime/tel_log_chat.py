"""Extracted from gama_harness (_tel_log_chat) into gama_core.runtime.tel_log_chat; live harness context resolved at call time."""


def _tel_log_chat(harness, req_id, sid, source, t0, out=None, cached=False):
    h = harness
    _CHAT_HIST_CTX = h._CHAT_HIST_CTX
    _TELE = h._TELE
    _cur_user = h._cur_user
    _hist_record = h._hist_record
    time = h.time
    try:
        if not cached:
            _hu = _cur_user()
            try:
                _hctx_t = _CHAT_HIST_CTX.get()
                if _hctx_t and str(_hctx_t[0]) == str(sid) and str(_hctx_t[1] or "").strip():
                    _hu = str(_hctx_t[1])
            except Exception:
                pass
            _hist_record(sid, _hu, (out or {}).get("say"),
                         reasoning=(out or {}).get("reasoning"),
                         steps=(out or {}).get("trajectory"),
                         model=(out or {}).get("model") or (out or {}).get("model_served") or "",
                         receipts=(out or {}).get("step_receipts"))
    except Exception:
        pass
    if _TELE is None:
        return
    try:
        _traj = (out or {}).get("trajectory") or []
        _errs = 0
        try:
            for _x in _traj:
                if isinstance(_x, dict) and _x.get("ok") is False:
                    _errs += 1
        except Exception:
            pass
        _TELE.log_req({
            "request_id": req_id, "sid": sid, "source": source,
            "class": (out or {}).get("class") or (out or {}).get("route") or "",
            "engine": (out or {}).get("engine") or (out or {}).get("fastpath") or ("cache" if cached else ""),
            "cached": bool(cached),
            "total_ms": int((time.time() - t0) * 1000),
            "tool_calls": len(_traj), "tool_errors": _errs,
            "escalated": bool((out or {}).get("escalated")),
            "fallback_used": bool((out or {}).get("escalated") or (out or {}).get("fallback_used")),
            "ok": bool((out or {}).get("ok", True)),
        })
    except Exception:
        pass

