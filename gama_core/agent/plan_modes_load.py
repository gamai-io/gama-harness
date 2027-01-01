"""Extracted from gama_harness (_plan_modes_load) into gama_core.agent.plan_modes_load; live harness context resolved at call time."""


def _plan_modes_load(harness):
    h = harness
    PLAN_MODES = h.PLAN_MODES
    PLAN_MODES_FILE = h.PLAN_MODES_FILE
    PLAN_MODES_LOCK = h.PLAN_MODES_LOCK
    json = h.json
    os = h.os
    try:
        if os.path.exists(PLAN_MODES_FILE):
            with open(PLAN_MODES_FILE, encoding="utf-8") as _f:
                _d = json.load(_f) or {}
            if isinstance(_d, dict):
                with PLAN_MODES_LOCK:
                    PLAN_MODES.update({str(k): str(v) for k, v in _d.items() if str(v) in ("plan", "act")})
    except Exception:
        pass

