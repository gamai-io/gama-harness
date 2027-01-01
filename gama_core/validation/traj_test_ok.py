"""Extracted from gama_harness (_traj_test_ok) into gama_core.validation.traj_test_ok; live harness context resolved at call time."""


def _traj_test_ok(harness, out):
    """True if trajectory has a SUCCESSFUL test_run/pytest (rc=0)."""
    h = harness
    json = h.json
    re = h.re
    try:
        for _t in ((out or {}).get("trajectory") or []):
            if not isinstance(_t, dict) or _t.get("ok") is False:
                continue
            _n = str(_t.get("tool") or _t.get("name") or "").lower()
            _a = _t.get("args") if isinstance(_t.get("args"), dict) else {}
            _r = _t.get("result") if isinstance(_t.get("result"), dict) else {}
            _cmd = " ".join(str(_a.get(_k) or "") for _k in ("cmd", "command", "script"))
            _rc = _r.get("rc", _t.get("rc"))
            _blob = (_cmd + " " + json.dumps(_r, ensure_ascii=False)[:2000]).lower()
            if _n == "test_run":
                _tr = _t.get("tests_ran")
                if _tr is None:
                    _tr = _r.get("tests_ran")
                if _tr is None:
                    _tr = _t.get("tests")
                if _tr is None:
                    _tr = _r.get("tests")
                if _tr is True:
                    return True
                _blob2 = (_cmd + " " + json.dumps(_r, ensure_ascii=False)[:2000]).lower()
                if _tr is None and ("passed" in _blob2 or re.search(r"\bcollected\b", _blob2)):
                    return True
                continue
            if _rc == 0 and ("pytest" in _blob or "passed" in _blob):
                return True
    except Exception:
        pass
    return False

