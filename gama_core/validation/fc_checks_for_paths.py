"""Extracted from gama_harness (_fc_checks_for_paths) into gama_core.validation.fc_checks_for_paths; live harness context resolved at call time."""


def _fc_checks_for_paths(harness, paths, sid=None):
    h = harness
    _fc_check_write = h._fc_check_write
    _out = {}
    for _p in (paths or []):
        if not _p:
            continue
        _s = str(_p)
        if _s not in _out:
            _out[_s] = _fc_check_write(sid, _s)
    return _out

