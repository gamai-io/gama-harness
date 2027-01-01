"""Extracted from gama_harness (_nt3_sched_ensure) into gama_core.runtime.nt3_sched_ensure; live harness context resolved at call time."""


def _nt3_sched_ensure(harness):
    """NATIVE_TOOLS_3_V1: jedan background thread (20s), starta se lijeno."""
    h = harness
    _NT3_SCHED_LOCK = h._NT3_SCHED_LOCK
    _NT3_SCHED_STARTED = h._NT3_SCHED_STARTED
    _nt3_sched_loop = h._nt3_sched_loop
    log = h.log
    threading = h.threading
    if _NT3_SCHED_STARTED[0]:
        return True
    with _NT3_SCHED_LOCK:
        if _NT3_SCHED_STARTED[0]:
            return True
        try:
            threading.Thread(target=_nt3_sched_loop, daemon=True).start()
            _NT3_SCHED_STARTED[0] = True
            log("NATIVE_TOOLS_3_V1: schedule loop startan (20s)")
        except Exception as _e:
            log("schedule loop start: %s" % str(_e)[:120], "warning")
            return False
    return True

