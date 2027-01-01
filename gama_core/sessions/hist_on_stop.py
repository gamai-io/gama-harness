"""Extracted from gama_harness (_hist_on_stop) into gama_core.sessions.hist_on_stop; live harness context resolved at call time."""


def _hist_on_stop(harness, sid, text, say):
    """STOP_HIST_IDEMPOTENT_V2: two places call this (outer watchdog + run_agent) -> one write."""
    h = harness
    HIST_MSG_MAX = h.HIST_MSG_MAX
    HIST_REASON_MAX = h.HIST_REASON_MAX
    _HIST_STOP_LOCK = h._HIST_STOP_LOCK
    _live_get = h._live_get
    _sess_deque = h._sess_deque
    _turn_reason_get = h._turn_reason_get
    _work_notes_get = h._work_notes_get
    try:
        with _HIST_STOP_LOCK:
            _d = _sess_deque(sid)
            _last_u = None
            for _m in reversed(list(_d)):
                if _m.get("role") == "user":
                    _last_u = str(_m.get("content") or "")
                    break
            _as = [str(x.get("content") or "") for x in list(_d)[-2:]
                   if str(x.get("role") or "") == "assistant"]
            if any("[ZAUSTAVLJENO" in _a for _a in _as):
                return
            # STOP_PARTIAL_KEEP_V1: keep already streamed partial answer in history instead of erasing it
            _say_stop = str(say or "Zaustavljeno.").strip()[:HIST_MSG_MAX]
            if _say_stop in ("", "Zaustavljeno.", "Zaustavljeno"):
                try:
                    _lv0 = _live_get(sid) or {}
                    _part0 = str(_lv0.get("partial") or "").strip()
                    if _part0:
                        _say_stop = _part0[:HIST_MSG_MAX]
                except Exception:
                    pass
            if str(_last_u or "").strip().lower() != str(text or "").strip().lower():
                _d.append({"role": "user", "content": str(text or "")})
            _content = (("" if ("[ZAUSTAVLJENO" in _say_stop) else (str(_say_stop) + "\n\n"))
                        + "[ZAUSTAVLJENO od korisnika]") if _say_stop and _say_stop != "Zaustavljeno." else "[ZAUSTAVLJENO od korisnika] Zaustavljeno."
            _am_stop = {"role": "assistant", "content": _content[:HIST_MSG_MAX]}
            try:
                _wn_st = _work_notes_get(sid)
                if _wn_st:
                    _am_stop["notes"] = _wn_st
                _rs_st = _turn_reason_get(sid)[:HIST_REASON_MAX]
                if _rs_st:
                    _am_stop["reasoning"] = _rs_st
            except Exception:
                pass
            _d.append(_am_stop)
    except Exception:
        pass

