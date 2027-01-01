"""Extracted from gama_harness (_ui_status) into gama_core.runtime.ui_status; live harness context resolved at call time."""


def _ui_status(harness, text, step=0, max_steps=0, sid=None, force=False):
    h = harness
    _UI_EVT_LOCK = h._UI_EVT_LOCK
    _live_track_status = h._live_track_status
    _subagent_active_update = h._subagent_active_update
    _ui_state = h._ui_state
    emit_event = h.emit_event
    time = h.time
    try:
        _sid, st = _ui_state(sid)
        _now = time.time()
        with _UI_EVT_LOCK:
            # UI_STEP_PERSIST_V1: step/max_steps must update even when the status text emit is
            # throttled; otherwise per-step "korak N/M" right after a tool result is dropped and
            # live meta stays stuck at "step 0/40".
            if step:
                st["step"] = int(step)
            if max_steps:
                st["max_steps"] = int(max_steps)
            if not force and (_now - float(st.get("last_status") or 0.0)) < 2.0:
                return
            st["last_status"] = _now
            _t0 = float(st.get("t0") or _now)
            _step = int(st.get("step") or 0)
            _mx = int(st.get("max_steps") or 0)
        _live_track_status(_sid, str(text or "")[:200], _step, _mx)
        try:
            if _sid and str(_sid).startswith("sub-"):
                _subagent_active_update(str(_sid), status="running", status_text=str(text or "")[:160],
                                        step=_step or 0, max_steps=_mx or 0)
        except Exception:
            pass
        _d = {"type": "status", "text": str(text or "")[:200],
              "elapsed_s": round(_now - _t0, 2), "step": _step, "max_steps": _mx,
              "ts": int(time.time())}
        if _sid:
            _d["sid"] = _sid
        emit_event(_d)
    except Exception:
        pass

