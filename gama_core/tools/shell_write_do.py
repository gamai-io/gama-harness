"""Extracted from gama_harness (_shell_write_do) into gama_core.tools.shell_write_do; live harness context resolved at call time."""


def _shell_write_do(harness, path, content, sid=None):
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _emit_diff_event = h._emit_diff_event
    _freeze_blocked = h._freeze_blocked
    _read_mark = h._read_mark
    _read_tests_preflight = h._read_tests_preflight
    os = h.os
    try:
        # SHELL_FREEZE_V1 (2026-11-30, blue team): `echo > f` bypassed FREEZE and the read-tests gate.
        _fz = _freeze_blocked(sid or _CUR_SID_V.get() or "", path, {"cmd": ">"})
        if _fz is not None:
            return _fz
        _rt = _read_tests_preflight("fs_write", {"path": path})
        if _rt is not None:
            return _rt
        _p = os.path.abspath(path)
        os.makedirs(os.path.dirname(_p) or ".", exist_ok=True)
        with open(_p, "w", encoding="utf-8") as f:
            f.write(content)
        try:
            _emit_diff_event(_p, "", content)
        except Exception:
            pass
        try:
            _read_mark(sid or _CUR_SID_V.get() or "", _p)
        except Exception:
            pass
        return {"ok": True, "rc": 0, "out": "", "path": _p,
                "note": "SHELL_WRITE_REDIRECT_V1: write redirected to fs_write (no shell quoting)"}
    except Exception as e:
        return {"ok": False, "err": "write: %s" % str(e)[:150]}

