"""Extracted from gama_harness (_repo_py) into gama_core.tools.repo_py; live harness context resolved at call time."""


def _repo_py(harness, root):
    """REPO_PY_V1 (2026-12-02): python from the repo (venv) instead of the system one.

    Finding from SWE-bench analysis: FINAL_TEST_VERIFY finished 80/80 with ok=false rc=4 because it called
    system python3 (3.12) on a repo that requires 3.9 -> pytest couldn't even run the tests.
    """
    h = harness
    WORKDIR = h.WORKDIR
    os = h.os
    sys = h.sys
    try:
        _m = os.path.join(str(root or "."), ".gama_py")
        if os.path.isfile(_m):
            _v = open(_m, encoding="utf-8").read().strip()
            if _v and os.path.isfile(_v):
                return _v
        _m2 = os.path.join("/tmp/swebench", "meta", os.path.basename(os.path.abspath(str(root or "."))) + ".py")
        if os.path.isfile(_m2):
            _v2 = open(_m2, encoding="utf-8").read().strip()
            if _v2 and os.path.isfile(_v2):
                return _v2
    except Exception:
        pass
    for _d in (".venv", "venv", "env", ".tox/py39"):
        _p = os.path.join(str(root or "."), _d, "bin", "python")
        if os.path.isfile(_p):
            return _p
    _ftvv = os.path.join(WORKDIR, ".venv_ftv", "bin", "python")
    if os.path.isfile(_ftvv):
        return _ftvv
    return sys.executable or "python3"

