"""Extracted from gama_harness (_sid_model_set) into gama_core.sessions.sid_model_set; live harness context resolved at call time."""


def _sid_model_set(harness, sid, model):
    """MIDTURN_MODEL_V1: override the model for an already-running session."""
    h = harness
    _SID_MODEL_LOCK = h._SID_MODEL_LOCK
    _SID_MODEL_OVERRIDE = h._SID_MODEL_OVERRIDE
    try:
        _s = str(sid or "").strip()
        if not _s:
            return False
        with _SID_MODEL_LOCK:
            if model:
                _SID_MODEL_OVERRIDE[_s] = str(model)
            else:
                _SID_MODEL_OVERRIDE.pop(_s, None)
            if len(_SID_MODEL_OVERRIDE) > 5000:
                for _ok in list(_SID_MODEL_OVERRIDE.keys())[:-5000]:
                    _SID_MODEL_OVERRIDE.pop(_ok, None)
        return True
    except Exception:
        return False

