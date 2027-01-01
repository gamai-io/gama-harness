"""Extracted from gama_harness (_model_fallback_target) into gama_core.llm.model_fallback_target; live harness context resolved at call time."""


def _model_fallback_target(harness):
    """Default fallback model: deepseek/deepseek-flash (V4.1 Flash, thinking)."""
    h = harness
    MODEL_ALIASES = h.MODEL_ALIASES
    _model_fallback_default = h._model_fallback_default
    _fb = _model_fallback_default()
    try:
        return str(MODEL_ALIASES.get(_fb.lower(), MODEL_ALIASES.get(_fb, _fb)) or _fb)
    except Exception:
        return _fb

