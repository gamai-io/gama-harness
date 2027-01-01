"""Extracted from gama_harness (_sid_last_dir_get) into gama_core.sessions.sid_last_dir_get; live harness context resolved at call time."""


def _sid_last_dir_get(harness):
    h = harness
    _SID_LAST_DIR = h._SID_LAST_DIR
    _cur_sid_now = h._cur_sid_now
    os = h.os
    try:
        _d = _SID_LAST_DIR.get(str(_cur_sid_now() or ""))
        if _d and os.path.isdir(_d):
            return _d
    except Exception:
        pass
    return None

