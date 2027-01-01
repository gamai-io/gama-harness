"""Extracted from gama_harness (_sess_files_update) into gama_core.sessions.sess_files_update; live harness context resolved at call time."""


def _sess_files_update(harness, sid, text, out):
    h = harness
    _SESS_FILES = h._SESS_FILES
    _re = h._re
    os = h.os
    try:
        _fs = []
        for _t in ((out or {}).get("trajectory") or []):
            if _t.get("ok") is False:
                continue
            _a = _t.get("args") or {}
            _p = str(_a.get("path") or _a.get("file") or "")
            if _p and os.path.isabs(_p):
                _fs.append(_p)
        for _p in _re.findall(r"(/[\w./@+-]+\.[A-Za-z0-9]{1,8})", str(text or "")):
            _fs.append(_p)
        if _fs:
            _key = str(sid or "default")
            _lst = _SESS_FILES.setdefault(_key, [])
            for _p in _fs:
                if _p in _lst:
                    _lst.remove(_p)
                _lst.append(_p)
            _SESS_FILES[_key] = _lst[-5:]
    except Exception:
        pass

