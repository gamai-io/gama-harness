"""Extracted from gama_harness (_ui_state) into gama_core.runtime.ui_state; live harness context resolved at call time."""


def _ui_state(harness, sid=None):
    h = harness
    _UI_EVT_LOCK = h._UI_EVT_LOCK
    _UI_EVT_STATE = h._UI_EVT_STATE
    _cur_sid_any = h._cur_sid_any
    time = h.time
    try:
        _sid = str(sid if sid is not None else (_cur_sid_any() or ""))
    except Exception:
        _sid = str(sid or "")
    with _UI_EVT_LOCK:
        st = _UI_EVT_STATE.get(_sid)
        if not isinstance(st, dict):
            if len(_UI_EVT_STATE) >= 2000:  # UI_STATE_EVICT_V1: ogranici rast mape
                try:
                    _now_ev = time.time()
                    _old_keys = [k for k, v in _UI_EVT_STATE.items()
                                 if isinstance(v, dict) and (_now_ev - float(v.get("t0") or 0)) > 3600]
                    for _ok in _old_keys[:1500]:
                        _UI_EVT_STATE.pop(_ok, None)
                    while len(_UI_EVT_STATE) >= 2000:
                        _UI_EVT_STATE.pop(next(iter(_UI_EVT_STATE)), None)
                except Exception:
                    pass
            st = {"phase": "", "tools": False, "last_status": 0.0, "t0": time.time(),
                  "step": 0, "max_steps": 0}
            _UI_EVT_STATE[_sid] = st
        return _sid, st

