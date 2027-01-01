"""Extracted from gama_harness (_cc_original_source) into gama_core.tools.cc_original_source; live harness context resolved at call time."""


def _cc_original_source(harness, sid, path, out):
    h = harness
    _cc_git_head_text = h._cc_git_head_text
    _cc_strip_read_text = h._cc_strip_read_text
    _ct_index_load = h._ct_index_load
    os = h.os
    try:
        _items = [x for x in _ct_index_load() if isinstance(x, dict)]
        _c = []
        for _it in _items:
            _isid = str(_it.get("sid") or "")
            if _isid and sid and _isid != str(sid):
                continue
            for _f in (_it.get("files") or []):
                if (str(_f.get("path") or "") == str(path) and _f.get("before_path")
                        and os.path.isfile(str(_f.get("before_path")))):
                    _c.append((float(_it.get("ts") or 0), str(_f.get("before_path"))))
        if _c:
            _c.sort(key=lambda x: x[0])
            with open(_c[0][1], "r", encoding="utf-8", errors="replace") as _f:
                return _f.read(), "change_before"
    except Exception:
        pass
    try:
        for _t in (out.get("trajectory") or []):
            if not isinstance(_t, dict) or str(_t.get("tool") or "") not in ("fs_read", "read", "read_file"):
                continue
            _ar = _t.get("args") if isinstance(_t.get("args"), dict) else {}
            _rs = _t.get("result") if isinstance(_t.get("result"), dict) else {}
            _p = _ar.get("path") or _rs.get("path") or _t.get("path")
            _txt = _rs.get("text") if isinstance(_rs.get("text"), str) else _t.get("text")
            if isinstance(_p, str) and os.path.realpath(_p) == str(path) and isinstance(_txt, str):
                return _cc_strip_read_text(_txt), "session_read"
    except Exception:
        pass
    _g = _cc_git_head_text(path)
    if _g is not None:
        return _g, "git_head"
    return None, "unknown"

