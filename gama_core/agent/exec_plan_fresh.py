"""Extracted from gama_harness (_exec_plan_fresh) into gama_core.agent.exec_plan_fresh; live harness context resolved at call time."""


def _exec_plan_fresh(harness, sid=None):
    """EXEC_PLAN_V1: the user just said 'execute plan/steps' -> writes are allowed."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _EXEC_PLAN = h._EXEC_PLAN
    time = h.time
    try:
        _s = str(sid if sid is not None else (_CUR_SID_V.get() or "default"))
        _t = float(_EXEC_PLAN.get(_s) or 0)
        if (time.time() - _t) < 300:
            return True
        try:
            return any((time.time() - float(v)) < 300 for v in _EXEC_PLAN.values())
        except Exception:
            return False
    except Exception:
        return False

