"""Extracted from gama_harness (_plan_read) into gama_core.agent.plan_read; live harness context resolved at call time."""


def _plan_read(harness, pid):
    h = harness
    _plan_id_ok = h._plan_id_ok
    _plan_path = h._plan_path
    os = h.os
    if not _plan_id_ok(pid):
        return None
    _p = _plan_path(pid)
    try:
        if os.path.isfile(_p):
            with open(_p, encoding="utf-8") as _f:
                return _f.read()
    except Exception:
        return None
    return None

