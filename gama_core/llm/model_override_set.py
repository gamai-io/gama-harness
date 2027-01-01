"""Extracted from gama_harness (_model_override_set) into gama_core.llm.model_override_set; live harness context resolved at call time."""


def _model_override_set(harness, model):
    h = harness
    _CUR_MODEL_V = h._CUR_MODEL_V
    try:
        _m = str(model or "").strip()
        _CUR_MODEL_V.set(_m or None)
    except Exception:
        pass

