"""Extracted from gama_harness (_plan_sid_set) into gama_core.agent.plan_sid_set; live harness context resolved at call time."""


def _plan_sid_set(harness, sid, mode):
    h = harness
    PLAN_MODES = h.PLAN_MODES
    PLAN_MODES_LOCK = h.PLAN_MODES_LOCK
    _plan_modes_save = h._plan_modes_save
    sid = str(sid or "")
    if not sid:
        return False
    mode = str(mode or "").lower()
    if mode not in ("plan", "act"):
        return False
    with PLAN_MODES_LOCK:
        PLAN_MODES[sid] = mode
        if len(PLAN_MODES) > 200:  # PLAN_MODES_PRUNE_V1: ne raste zauvek
            for _k in list(PLAN_MODES.keys())[:len(PLAN_MODES) - 200]:
                if _k != sid:
                    PLAN_MODES.pop(_k, None)
    _plan_modes_save()
    return True

