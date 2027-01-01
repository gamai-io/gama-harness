"""Extracted from gama_harness (_test_snapshot) into gama_core.storage.test_snapshot; live harness context resolved at call time."""


def _test_snapshot(harness, cwd):
    """TEST_INTEGRITY_V1: sha256 postojecih test fajlova u projektu (max 60)."""
    h = harness
    _fh = h._fh
    _re = h._re
    os = h.os
    _out = {}
    try:
        _root = str(cwd or "")
        if not _root or not os.path.isdir(_root):
            return _out
        for _dp, _dn, _fn in os.walk(_root, topdown=True):
            _dn[:] = [d for d in _dn if d not in (".git", "__pycache__", "node_modules", ".venv", "venv", ".mypy_cache")]
            for _f in _fn:
                if _re.match(r"(?i)^(test_.*\.py|.*_test\.py|conftest\.py|pytest\.ini|tox\.ini)$", _f):
                    _fp = os.path.join(_dp, _f)
                    try:
                        _out[_fp] = _fh(_fp)[:16]
                    except Exception:
                        pass
            if len(_out) > 60:
                break
    except Exception:
        return {}
    return _out

