"""Extracted from gama_harness (gama_regression_guard); live harness context resolved at call time."""


def regression_guard(harness, out, text):
    """REGRESSION_GUARD_V1 (2026-12-02): visible tests of the modules the agent touched must be green.

    Finding (both sisters + SWE data): 4 of 9 failures have all FAIL_TO_PASS green, but fail on
    PASS_TO_PASS — the agent fixes the issue and breaks something else. The tests for that are VISIBLE in the repo; it is enough
    to run them after the change and return the exact FAILED list to the agent.
    Returns (failed_list, hint) or None.
    """
    h = harness
    _pytest_failures = h._pytest_failures
    _repo_loop_repo_dir = h._repo_loop_repo_dir
    _tests_for_path = h._tests_for_path
    log = h.log
    os = h.os
    try:
        if str(os.environ.get("GAMA_REGRESSION_GUARD", "1")).strip().lower() in ("0", "false", "off", "no"):
            return None
        if not isinstance(out, dict):
            return None
        _traj = out.get("trajectory") or []
        _repo = _repo_loop_repo_dir(text, _traj)
        if not _repo:
            return None
        _changed = []
        for _t in _traj:
            if not isinstance(_t, dict) or not _t.get("ok"):
                continue
            if str(_t.get("tool")) not in ("fs_write", "fs_edit", "multi_file_edit", "apply_patch"):
                continue
            _a = _t.get("args") or {}
            _p = str(_a.get("path") or _a.get("file") or "")
            if _p.endswith(".py") and "test" not in os.path.basename(_p):
                _changed.append(_p)
        if not _changed:
            return None
        _tests = []
        for _p in _changed[-4:]:
            for _tf in _tests_for_path(_repo, _p):
                if _tf not in _tests:
                    _tests.append(_tf)
        if not _tests:
            return None
        _rc, _fails, _tail = _pytest_failures(_repo, _tests[:3],
                                              timeout=int(os.environ.get("GAMA_REGRESSION_T", "90") or 90))
        if _rc in (-1, 4, 5):
            return None
        if not _fails and _rc == 0:
            return None
        log("REGRESSION_GUARD_V1: %d FAILED u %s" % (len(_fails), ",".join(_tests[:2])))
        _hint = ("Pokreni i popravi VIDLJIVE testove modula koje si dirao: `python -m pytest %s -q`.\n"
                 "FAILED: %s\nAko je neki od njih padao i PRIJE tvoje izmjene, reci to eksplicitno."
                 % (" ".join(_tests[:3]), " | ".join(_fails[:5]) if _fails else _tail))
        return _fails, _hint
    except Exception:
        return None


