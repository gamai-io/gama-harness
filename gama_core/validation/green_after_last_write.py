"""Extracted from gama_harness (_green_after_last_write) into gama_core.validation.green_after_last_write; live harness context resolved at call time."""


def _green_after_last_write(harness, traj):
    """PROOF_AFTER_WRITE_V1: is there a SUCCESSFUL check (test/compile) AFTER the last change?"""
    h = harness
    _EVID_TEST_CMD_RE = h._EVID_TEST_CMD_RE
    _last_write_idx = h._last_write_idx
    _re = h._re
    try:
        _w = _last_write_idx(traj)
        if _w < 0:
            return False
        for _t in (traj or [])[_w + 1:]:
            if not isinstance(_t, dict) or not _t.get("ok") or _t.get("masked"):
                continue
            _tn = str(_t.get("tool") or "")
            _cmd = str((_t.get("args") or {}).get("cmd") or ( _t.get("args") or {}).get("command") or "")
            _out = str(_t.get("out_tail_n") or _t.get("out") or _t.get("out_tail") or "")
            if _tn in ("run", "shell", "bash", "test_run"):
                # GREEN_CMD_ONLY_V1: test se prepoznaje po KOMANDI, ne po tekstu izlaza
                if _re.search(_EVID_TEST_CMD_RE, _cmd):
                    _pos = bool(_re.search(r"(?i)\b\d+\s+passed\b", _out)) or (
                        bool(_re.search(r"(?i)(py_compile|compileall|ruff|mypy|tsc)", _cmd)) and not _out.strip())
                    _neg = bool(_re.search(r"(?i)\b[1-9]\d*\s+(?:failed|error)", _out)) or \
                        bool(_re.search(r"(?i)(traceback \(most recent call last\)|no tests ran|no such file)", _out))
                    if _pos and not _neg:
                        return True
            if _tn in ("lsp_diagnostics", "dev_run", "test_run"):
                _o2 = str(_t.get("out") or _t.get("out_tail") or "")
                if _re.search(r"(?i)(\b\d+\s+passed\b|0\s+(errors|diagnostics)|no issues)", _o2):
                    return True
                if _tn == "lsp_diagnostics" and not _o2.strip():
                    return False
                if _re.search(r"(?i)(\bfailed\b|\d+\s+errors?|traceback)", _o2):
                    return False
        return False
    except Exception:
        return False

