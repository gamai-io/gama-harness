"""Extracted from gama_harness (_nt_tests_ran) into gama_core.validation.nt_tests_ran; live harness context resolved at call time."""


def _nt_tests_ran(harness, cmd, out):
    """TEST_RESULT_HINT_V1: did the command ACTUALLY run tests (not just compile)?"""
    h = harness
    _re = h._re
    _c = str(cmd or "").lower()
    _o = str(out or "").lower()
    try:
        if "pytest" in _c:
            return ("no tests ran" not in _o) and ((" passed" in _o) or (" failed" in _o))
        if "go test" in _c:
            return ("no test files" not in _o) and bool(_re.search(r"(?m)^ok\s+\S+", _o))
        if "cargo test" in _c:
            _m = _re.search(r"running (\d+) tests?", _o)
            return bool(_m and int(_m.group(1)) > 0 and "test result: ok" in _o)
        if "npm" in _c:
            return ("passing" in _o) or ("tests passed" in _o) or ("test suites:" in _o)
    except Exception:
        return False
    return False

