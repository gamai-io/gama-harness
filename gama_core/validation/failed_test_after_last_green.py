"""Extracted from gama_harness (_failed_test_after_last_green) into gama_core.validation.failed_test_after_last_green; live harness context resolved at call time."""


def _failed_test_after_last_green(harness, traj):
    """FAIL_AFTER_GREEN_V1: did the LAST check fail (rc != 0 / failed)? Then there's no 'ok'."""
    h = harness
    _EVID_TEST_CMD_RE = h._EVID_TEST_CMD_RE
    _re = h._re
    _test_output_failed = h._test_output_failed
    try:
        _last = None
        for _t in (traj or []):
            if not isinstance(_t, dict):
                continue
            _tn = str(_t.get("tool") or "")
            _cmd = str((_t.get("args") or {}).get("cmd") or ( _t.get("args") or {}).get("command") or "")
            _out = str(_t.get("out_tail_n") or _t.get("out") or _t.get("out_tail") or "")
            if _tn in ("run", "shell", "bash", "test_run") and _re.search(_EVID_TEST_CMD_RE, _cmd):
                _last = _t
        if _last is None:
            return False
        if not _last.get("ok"):
            return True
        _o = str(_last.get("out_tail_n") or _last.get("out") or _last.get("out_tail") or "")
        # FAIL_STRICT_V1 (blue team): cover SyntaxError/AssertionError/FAILED without "error:" too
        return bool(_test_output_failed(_o)
                    or _re.search(r"(?i)(SyntaxError|IndentationError|AssertionError|"
                                  r"Traceback \(most recent call last\)|no tests ran|^E\s)", _o, _re.M))
    except Exception:
        return False

