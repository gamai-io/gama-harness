"""Extracted from gama_harness (_update_job_get) into gama_core.runtime.update_job_get; live harness context resolved at call time."""


def _update_job_get(harness):
    h = harness
    _UPDATE_JOB = h._UPDATE_JOB
    _UPDATE_JOB_LOCK = h._UPDATE_JOB_LOCK
    _version = h._version
    try:
        with _UPDATE_JOB_LOCK:
            _o = dict(_UPDATE_JOB)
        _o["ok"] = True
        _o["current"] = _version()
        return _o
    except Exception:
        return {"ok": True, "state": "idle", "current": _version()}

