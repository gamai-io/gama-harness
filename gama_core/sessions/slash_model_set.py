"""Extracted from gama_harness (_slash_model_set) into gama_core.sessions.slash_model_set; live harness context resolved at call time."""


def _slash_model_set(harness, sid, model):
    h = harness
    _SLASH_MODELS = h._SLASH_MODELS
    _SLASH_MODELS_LOCK = h._SLASH_MODELS_LOCK
    _s = str(sid or "")
    with _SLASH_MODELS_LOCK:
        if model:
            _SLASH_MODELS[_s] = str(model)
        else:
            _SLASH_MODELS.pop(_s, None)

