"""Extracted from gama_harness (_traj_tests_after_last_change) into gama_core.validation.traj_tests_after_last_change; live harness context resolved at call time."""


def _traj_tests_after_last_change(harness, out):
    """True if the last SUCCESSFUL test_run/pytest is after the last modification in the trajectory."""
    h = harness
    _VERIFY_MUT_TOOLS = h._VERIFY_MUT_TOOLS
    json = h.json
    re = h.re
    try:
        _traj = (out or {}).get("trajectory") or []
        _test_i = -1
        _mut_i = -1
        for _i, _t in enumerate(_traj):
            if not isinstance(_t, dict):
                continue
            _n = str(_t.get("tool") or _t.get("name") or "").lower()
            _ok = _t.get("ok") is not False
            if _n in _VERIFY_MUT_TOOLS:
                if _ok:
                    _mut_i = _i
                continue
            if _n == "test_run":
                if _ok:
                    _r0 = _t.get("result") if isinstance(_t.get("result"), dict) else {}
                    _tr = _t.get("tests_ran", _r0.get("tests_ran"))
                    if _tr is True:
                        _test_i = _i
                    elif _tr is None:
                        _blob0 = json.dumps(_r0, ensure_ascii=False).lower()
                        if "passed" in _blob0 or re.search(r"\bcollected\b", _blob0):
                            _test_i = _i
                continue
            _a = _t.get("args") if isinstance(_t.get("args"), dict) else {}
            _cmd = " ".join(str(_a.get(_k) or "") for _k in ("cmd", "command", "script")).lower()
            _r = _t.get("result") if isinstance(_t.get("result"), dict) else {}
            _rc = _r.get("rc", _t.get("rc"))
            if _ok and _rc == 0 and ("pytest" in _cmd or "passed" in _cmd):
                _test_i = _i
        return _test_i >= 0 and _test_i > _mut_i
    except Exception:
        return False

