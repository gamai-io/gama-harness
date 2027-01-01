"""Extracted from gama_harness (_sid_last_dir_clear) into gama_core.sessions.sid_last_dir_clear; live harness context resolved at call time."""


def _sid_last_dir_clear(harness, sid, path):
    h = harness
    _SID_LAST_DIR = h._SID_LAST_DIR
    os = h.os
    try:
        _sid = str(sid or "")
        _cur = _SID_LAST_DIR.get(_sid) or ""
        if not path or not _cur or _cur == _cur and (_cur == path or _cur.startswith(path + os.sep)):
            if not os.path.isdir(_cur):
                _SID_LAST_DIR.pop(_sid, None)
        if path and (_cur == path or _cur.startswith(path + os.sep)):
            _SID_LAST_DIR.pop(_sid, None)
    except Exception:
        pass

