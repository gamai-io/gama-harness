"""Extracted from gama_harness (_sid_last_dir_set) into gama_core.sessions.sid_last_dir_set; live harness context resolved at call time."""


def _sid_last_dir_set(harness, path, sid=None):
    h = harness
    _SID_LAST_DIR = h._SID_LAST_DIR
    _cur_sid_now = h._cur_sid_now
    os = h.os
    try:
        _d = os.path.dirname(os.path.abspath(str(path)))
        _sid = str(sid if sid is not None else (_cur_sid_now() or ""))
        if _d and os.path.isdir(_d):
            _SID_LAST_DIR[_sid] = _d
            if len(_SID_LAST_DIR) > 200:
                _SID_LAST_DIR.pop(next(iter(_SID_LAST_DIR)), None)
    except Exception:
        pass

