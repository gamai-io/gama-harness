"""Extracted from gama_harness (_dev_py_files) into gama_core.tools.dev_py_files; live harness context resolved at call time."""


def _dev_py_files(harness, cwd, limit=200):
    h = harness
    os = h.os
    _out = []
    try:
        for _dp, _dn, _fn in os.walk(cwd):
            _dn[:] = [d for d in _dn if d not in (".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", "target")]
            for _f in _fn:
                if _f.endswith(".py"):
                    _out.append(os.path.join(_dp, _f))
            if len(_out) >= limit:
                break
    except Exception:
        pass
    return _out[:limit]

