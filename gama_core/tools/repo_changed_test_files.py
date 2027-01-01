"""Extracted from gama_harness (_repo_changed_test_files) into gama_core.tools.repo_changed_test_files; live harness context resolved at call time."""


def _repo_changed_test_files(harness, repo):
    """REPO_LOOP_V2 (2026-12-02): derive CONCRETE test files to run from the git diff.

    Why: the loop said "run the tests" without a command, so the model wandered. This way it gets
    the exact command for the modules it touched (visible repo tests — nothing hidden).
    """
    h = harness
    os = h.os
    subprocess = h.subprocess
    try:
        if not repo or not os.path.isdir(repo):
            return []
        _p = subprocess.run(["git", "diff", "--name-only", "HEAD"], cwd=repo, capture_output=True,
                            text=True, timeout=15)
        _changed = [x.strip() for x in (_p.stdout or "").splitlines() if x.strip().endswith(".py")]
        _out = []
        for _f in _changed[:6]:
            if os.path.basename(_f).startswith("test_"):
                continue
            _stem = os.path.basename(_f)[:-3]
            _d = os.path.dirname(_f)
            for _cand in ("%s/test_%s.py" % (_d, _stem), "%s/tests/test_%s.py" % (_d, _stem),
                          "tests/test_%s.py" % _stem, "testing/test_%s.py" % _stem,
                          "test/test_%s.py" % _stem, "%s/%s_test.py" % (_d, _stem)):
                _full = os.path.join(repo, _cand.lstrip("./"))
                if os.path.isfile(_full) and _cand not in _out:
                    _out.append(_cand)
            # glob fallback: modul "rewrite" -> testing/test_assertrewrite.py
            try:
                import glob as _g2
                for _hit in _g2.glob(os.path.join(repo, "**", "test_*%s*.py" % _stem), recursive=True)[:2]:
                    _rel = os.path.relpath(_hit, repo)
                    if _rel not in _out:
                        _out.append(_rel)
            except Exception:
                pass
        return _out[:3]
    except Exception:
        return []

