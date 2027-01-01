"""Extracted from gama_harness (_ui_phase) into gama_core.runtime.ui_phase; live harness context resolved at call time."""


def _ui_phase(harness, phase, sid=None):
    h = harness
    _UI_EVT_LOCK = h._UI_EVT_LOCK
    _live_track_phase = h._live_track_phase
    _ui_state = h._ui_state
    emit_event = h.emit_event
    time = h.time
    try:
        _p = str(phase or "").strip().lower()
        if not _p:
            return
        _sid, st = _ui_state(sid)
        with _UI_EVT_LOCK:
            _cur = str(st.get("phase") or "")
            if _cur in ("done", "error") and _p != "answering":
                return
            if _cur == _p and _p not in ("done", "error"):
                return
            st["phase"] = _p
        _live_track_phase(_sid, _p)
        _d = {"type": "phase", "phase": _p, "ts": int(time.time())}
        if _sid:
            _d["sid"] = _sid
        emit_event(_d)
    except Exception:
        pass

