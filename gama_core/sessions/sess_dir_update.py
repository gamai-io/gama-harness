"""Extracted from gama_harness (_sess_dir_update) into gama_core.sessions.sess_dir_update; live harness context resolved at call time."""


def _sess_dir_update(harness, sid, text):
    h = harness
    _SESS_DIR = h._SESS_DIR
    _re = h._re
    os = h.os
    try:
        _t = str(text or "")
        _dirs = []
        for _p in _re.findall(r"(/[\w./@+-]+\.[A-Za-z0-9]{1,8})", _t):
            _d = os.path.dirname(_p)
            if os.path.isdir(_d):
                _dirs.append(_d)
        for _d in _re.findall(r"(/[\w./@+-]+)", _t):
            if not _re.search(r"\.[A-Za-z0-9]{1,8}$", _d) and os.path.isdir(_d):
                _dirs.append(_d)
        if _dirs:
            _SESS_DIR[str(sid or "default")] = _dirs[-1]
    except Exception:
        pass

