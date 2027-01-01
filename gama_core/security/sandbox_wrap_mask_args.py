"""Extracted from gama_harness (_sandbox_wrap_mask_args) into gama_core.security.sandbox_wrap_mask_args; live harness context resolved at call time."""


def _sandbox_wrap_mask_args(harness):
    """Bwrap argumenti za maskiranje tajni u shell/run sandboxu (ne skriva kod harnessa)."""
    h = harness
    _SANDBOX_MASK_DIRS = h._SANDBOX_MASK_DIRS
    _SANDBOX_MASK_FILES = h._SANDBOX_MASK_FILES
    _SANDBOX_MASK_GLOBS = h._SANDBOX_MASK_GLOBS
    os = h.os
    _out = []
    _secret_files = [x for x in _SANDBOX_MASK_FILES
                     if x not in ("workspace/gama_harness.py", "workspace/gama_policy.py",
                                  "workspace/gama_sigil_guard.py", "workspace/gama_approval.py")]
    for _mf in _secret_files:
        try:
            if os.path.exists(_mf) and not os.path.isdir(_mf):
                _out += ["--ro-bind", "/dev/null", _mf]
        except Exception:
            pass
    for _md in _SANDBOX_MASK_DIRS:
        try:
            if os.path.isdir(_md):
                _out += ["--tmpfs", _md]
        except Exception:
            pass
    try:
        import glob as _mg
        for _mp in _SANDBOX_MASK_GLOBS:
            for _mf in _mg.glob(_mp):
                try:
                    if os.path.isdir(_mf):
                        _out += ["--tmpfs", _mf]
                    elif os.path.isfile(_mf):
                        _out += ["--ro-bind", "/dev/null", _mf]
                except Exception:
                    pass
    except Exception:
        pass
    return _out

