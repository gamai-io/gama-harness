"""Extracted from gama_harness (_stream_turn_abort) into gama_core.runtime.stream_turn_abort; live harness context resolved at call time."""


def _stream_turn_abort(harness, sid):
    """STREAM_ABORT_V1: idempotent cooperative cancel for SSE disconnect/deadline."""
    h = harness
    _cancel_sid_io = h._cancel_sid_io
    _deadline_mark = h._deadline_mark
    _stop_flag_set = h._stop_flag_set
    _s = str(sid or "").strip()
    if not _s:
        return
    try:
        _stop_flag_set(_s)
    except Exception:
        pass
    try:
        _deadline_mark(_s)
    except Exception:
        pass
    try:
        _cancel_sid_io(_s)
    except Exception:
        pass

