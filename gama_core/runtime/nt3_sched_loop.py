"""Extracted from gama_harness (_nt3_sched_loop) into gama_core.runtime.nt3_sched_loop; live harness context resolved at call time."""


def _nt3_sched_loop(harness):
    h = harness
    _nt3_sched_tick = h._nt3_sched_tick
    log = h.log
    time = h.time
    while True:
        try:
            _nt3_sched_tick()
        except Exception as _e:
            log("schedule tick: %s" % str(_e)[:160], "warning")
        time.sleep(20)

