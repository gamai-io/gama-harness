"""Extracted from gama_harness (_model_override_get) into gama_core.llm.model_override_get; live harness context resolved at call time."""


def _model_override_get(harness):
    h = harness
    _CUR_MODEL_V = h._CUR_MODEL_V
    _CUR_SID_V = h._CUR_SID_V
    _SID_MODEL_LOCK = h._SID_MODEL_LOCK
    _SID_MODEL_OVERRIDE = h._SID_MODEL_OVERRIDE
    try:
        _sid = str(_CUR_SID_V.get() or "")
        if _sid:
            with _SID_MODEL_LOCK:
                _sm = _SID_MODEL_OVERRIDE.get(_sid)
            if _sm:
                return _sm
        return _CUR_MODEL_V.get() or None
    except Exception:
        return None

