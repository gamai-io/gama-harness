"""Extracted from gama_harness (_stop_flag_set) into gama_core.runtime.stop_flag_set; live harness context resolved at call time."""


def _stop_flag_set(harness, sid):
    h = harness
    _STOP_FLAGS = h._STOP_FLAGS
    _STOP_FLAGS_LOCK = h._STOP_FLAGS_LOCK
    _STOP_FLAGS_MAX = h._STOP_FLAGS_MAX
    time = h.time
    _s = str(sid or "").strip()
    if not _s:
        return
    with _STOP_FLAGS_LOCK:
        _STOP_FLAGS[_s] = time.time()
        while len(_STOP_FLAGS) > _STOP_FLAGS_MAX:
            try:
                _oldk = min(_STOP_FLAGS, key=_STOP_FLAGS.get)
            except Exception:
                break
            if _oldk == _s:
                break
            _STOP_FLAGS.pop(_oldk, None)

