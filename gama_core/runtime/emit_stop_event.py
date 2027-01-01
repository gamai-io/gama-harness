"""Extracted from gama_harness (_emit_stop_event) into gama_core.runtime.emit_stop_event; live harness context resolved at call time."""


def _emit_stop_event(harness, sid=None):
    h = harness
    emit_event = h.emit_event
    time = h.time
    try:
        _ev = {"type": "gama_stop", "ts": int(time.time())}
        _s = str(sid or "").strip()
        if _s:
            _ev["sid"] = _s
        emit_event(_ev)
    except Exception:
        pass

