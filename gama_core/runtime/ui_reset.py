"""Extracted from gama_harness (_ui_reset) into gama_core.runtime.ui_reset; live harness context resolved at call time."""


def _ui_reset(harness, sid=None):
    h = harness
    _UI_EVT_LOCK = h._UI_EVT_LOCK
    _UI_EVT_STATE = h._UI_EVT_STATE
    _ui_state = h._ui_state
    time = h.time
    try:
        _sid, _ = _ui_state(sid)
        with _UI_EVT_LOCK:
            _UI_EVT_STATE[_sid] = {"phase": "", "tools": False, "last_status": 0.0,
                                   "t0": time.time(), "step": 0, "max_steps": 0}
    except Exception:
        pass

