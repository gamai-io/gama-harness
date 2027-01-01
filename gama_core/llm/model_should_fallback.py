"""Extracted from gama_harness (_model_should_fallback) into gama_core.llm.model_should_fallback; live harness context resolved at call time."""


def _model_should_fallback(harness, res, eff, ovr):
    h = harness
    _free_model_id = h._free_model_id
    _model_failure_transient = h._model_failure_transient
    _model_fallback_state = h._model_fallback_state
    _model_fallback_target = h._model_fallback_target
    try:
        if not _model_failure_transient(res):
            return False
        _e = str(eff or "").strip()
        if not _e:
            return False
        if _free_model_id(_e):
            return False
        _fb = _model_fallback_target()
        if _e.lower() == _fb.lower():
            return False
        _st = _model_fallback_state()
        if _st and _st.get("from") and _e == str(_st.get("from")):
            return True
        return bool(ovr and _e == str(ovr))
    except Exception:
        return False

