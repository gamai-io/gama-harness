"""Extracted from gama_harness (_rewind_cur_ts) into gama_core.storage.rewind_cur_ts; live harness context resolved at call time."""


def _rewind_cur_ts(harness, sid):
    """UNDO_TURN_V1: ts of the last user message of the turn (start of the current turn)."""
    h = harness
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    _rewind_load = h._rewind_load
    _rewind_sid_lock = h._rewind_sid_lock
    time = h.time
    _ts = 0.0
    try:
        with _rewind_sid_lock(sid):  # REWIND_SID_LOCK_V1
            _recs = _rewind_load(str(sid or "default"))
        if _recs:
            _ts = float(_recs[-1].get("user_ts") or _recs[-1].get("ts") or 0)
    except Exception:
        _ts = 0.0
    if not _ts:
        try:
            with SESSIONS_LOCK:
                _msgs = list(SESSIONS.get(str(sid or "default")) or [])
            for _m in reversed(_msgs):
                if isinstance(_m, dict) and str(_m.get("role") or "") == "user":
                    _ts = float(_m.get("ts") or 0) or (time.time() - 1.0)
                    break
        except Exception:
            _ts = 0.0
    return _ts

