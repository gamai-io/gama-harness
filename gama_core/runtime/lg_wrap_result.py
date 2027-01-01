"""Extracted from gama_harness (_lg_wrap_result) into gama_core.runtime.lg_wrap_result; live harness context resolved at call time."""


def _lg_wrap_result(harness, name, args, result):
    """LOOP_GUARD_DIFF_CORE_V1: after a successful write compare content hash; N times same -> nudge."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _LOOP_GUARD = h._LOOP_GUARD
    log = h.log
    os = h.os
    try:
        if (str(os.environ.get("GAMA_LOOP_GUARD", "1")).strip().lower() in ("0", "false", "off", "no")
                or str(name) not in ("fs_edit", "fs_write", "multi_file_edit", "apply_patch", "file_put", "write_file")
                or not isinstance(result, dict) or not result.get("ok")):
            return result
        _p = str((args or {}).get("path") or (args or {}).get("file") or "")
        if not _p or not os.path.isfile(_p):
            return result
        import hashlib as _hl4
        _st = _LOOP_GUARD.get(str(_CUR_SID_V.get() or "default"))
        if _st is None:
            return result
        _ds = _hl4.sha256(open(_p, "rb").read()).hexdigest()[:16]
        if _ds == _st.get("write_sig"):
            _st["write_same"] = int(_st.get("write_same") or 0) + 1
            _n = int(os.environ.get("GAMA_LOOP_DIFF_N", "3") or 3)
            if _st["write_same"] >= _n:
                _st["write_same"] = 0
                result["loop_guard"] = "sadrzaj se %dx ne mijenja — ispravi UZROK, ne ponavljaj istu izmjenu" % _n
                log("LOOP_GUARD_DIFF_CORE_V1: isti sadrzaj %dx (nudge)" % _n)
        else:
            _st["write_sig"] = _ds
            _st["write_same"] = 0
    except Exception:
        pass
    return result

