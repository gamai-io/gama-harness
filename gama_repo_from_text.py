"""Extracted from gama_harness (gama_repo_from_text); live harness context resolved at call time."""


def repo_from_text(harness, text):
    """REPO_FROM_TEXT_V1 (2026-12-03): nearest git repo from a path in the text.

    Bug (measured on 8365): `_code_project_dir(text)` returned the harness cwd (workspace),
    so localization looked at the wrong repo (hit research/.../designs.py).
    """
    h = harness
    _re = h._re
    os = h.os
    try:
        _txt = str(text or "")
        _cands = _re.findall(r"(/(?:[\w.@+-]+/)*[\w.@+-]+)", _txt)
        _cands.sort(key=len, reverse=True)
        for _p in _cands[:400]:
            _p0 = _p
            _p = _p.rstrip(".,;:)")  # REPO_PATH_TRAILING_PUNCT_V1: "folderu /x/repo. Popravi"
            if not os.path.exists(_p):
                _p = _p0
            if not os.path.exists(_p):
                continue
            _d = _p if os.path.isdir(_p) else os.path.dirname(_p)
            # VALID_REPO_ROOT_V1 (2026-12-08, GENERAL_TASKS_AUDIT: `/tmp/.git` exists as
            # _repomap2 60.1s, _tests_for_path glob >300s, zadatak UMRTAO). `git rev-parse`
            for _ in range(6):
                _gp = os.path.join(_d, ".git")
                if os.path.exists(_gp):
                    try:
                        import subprocess as _spv2
                        _rr2 = _spv2.run(["git", "-C", _d, "rev-parse", "--show-toplevel"],
                                         capture_output=True, text=True, timeout=5)
                        if _rr2.returncode == 0 and (_rr2.stdout or "").strip():
                            return _d
                    except Exception:
                        pass
                _nd = os.path.dirname(_d.rstrip("/"))
                if _nd == _d or not _nd:
                    break
                _d = _nd
            return ""
            for _ in range(0):
                pass
                _nd = os.path.dirname(_d.rstrip("/"))
                if _nd == _d or not _nd:
                    break
                _d = _nd
    except Exception:
        pass
    return ""


