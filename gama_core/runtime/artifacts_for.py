"""Extracted from gama_harness (_artifacts_for) into gama_core.runtime.artifacts_for; live harness context resolved at call time."""


def _artifacts_for(harness, sid):
    h = harness
    _SESS_ARTIFACTS = h._SESS_ARTIFACTS
    _SESS_ARTIFACTS_LOCK = h._SESS_ARTIFACTS_LOCK
    try:
        with _SESS_ARTIFACTS_LOCK:
            return list(_SESS_ARTIFACTS.get(str(sid) or "") or [])
    except Exception:
        return []

