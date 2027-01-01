"""Extracted from gama_harness (_update_job_set) into gama_core.runtime.update_job_set; live harness context resolved at call time."""


def _update_job_set(harness, **kw):
    h = harness
    _UPDATE_JOB = h._UPDATE_JOB
    _UPDATE_JOB_LOCK = h._UPDATE_JOB_LOCK
    time = h.time
    try:
        with _UPDATE_JOB_LOCK:
            _UPDATE_JOB.update(kw)
            _UPDATE_JOB['ts'] = time.time()
    except Exception:
        pass
