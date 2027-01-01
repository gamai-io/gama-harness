"""Extracted from gama_harness (_models_with_health) into gama_core.llm.models_with_health; live harness context resolved at call time."""


def _models_with_health(harness, models):
    h = harness
    _model_health_state = h._model_health_state
    _out = []
    for _m in (models or []):
        if not isinstance(_m, dict):
            continue
        _mm = dict(_m)
        _mm["healthy"] = _model_health_state(_mm.get("id"))
        _out.append(_mm)
    return _out

