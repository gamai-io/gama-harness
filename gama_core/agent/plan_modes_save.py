"""Extracted from gama_harness (_plan_modes_save) into gama_core.agent.plan_modes_save; live harness context resolved at call time."""


def _plan_modes_save(harness):
    h = harness
    PLAN_MODES = h.PLAN_MODES
    PLAN_MODES_FILE = h.PLAN_MODES_FILE
    PLAN_MODES_LOCK = h.PLAN_MODES_LOCK
    json = h.json
    os = h.os
    try:
        with PLAN_MODES_LOCK:
            _d = dict(PLAN_MODES)
        _tmp = PLAN_MODES_FILE + ".tmp"
        with open(_tmp, "w", encoding="utf-8") as _f:
            json.dump(_d, _f, ensure_ascii=False)
        os.replace(_tmp, PLAN_MODES_FILE)
    except Exception:
        pass

