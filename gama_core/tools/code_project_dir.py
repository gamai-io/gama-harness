"""Extracted from gama_harness (_code_project_dir) into gama_core.tools.code_project_dir; live harness context resolved at call time."""


def _code_project_dir(harness, text, traj=None):
    """CODE_PROJECT_DIR_V1: najblizi korijen projekta (marker .git/pyproject/package.json/tests)."""
    h = harness
    _code_paths_from = h._code_paths_from
    _re = h._re
    os = h.os
    try:
        _paths = [p for p in _code_paths_from(text, traj) if os.path.exists(p)]
        _cands = []
        for _p in _paths[:12]:
            _d = _p if os.path.isdir(_p) else os.path.dirname(_p)
            for _ in range(8):
                if not _d or _d == "/":
                    break
                if any(os.path.exists(os.path.join(_d, _m)) for _m in
                       (".git", "pyproject.toml", "setup.py", "package.json", "pytest.ini", "tox.ini", "go.mod", "Cargo.toml")):
                    _cands.append(_d)
                    break
                _d = os.path.dirname(_d)
        if _cands:
            return max(_cands, key=lambda x: x.count("/"))
        if _paths:
            _p0 = _paths[0]
            return _p0 if os.path.isdir(_p0) else os.path.dirname(_p0)
        _mref = _re.findall(r"(/[\w.@+-]+(?:/[\w.@+-]+)+)", str(text or ""))
        for _p0 in sorted(_mref, key=len, reverse=True)[:8]:
            _d0 = _p0 if _p0.endswith("/") else os.path.dirname(_p0)
            if _d0 and os.path.isdir(_d0):
                return _d0
        if _mref:
            return ""
    except Exception:
        pass
    try:
        return os.getcwd()
    except Exception:
        return ""

