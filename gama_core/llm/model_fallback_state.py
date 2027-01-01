"""Extracted from gama_harness (_model_fallback_state) into gama_core.llm.model_fallback_state; live harness context resolved at call time."""


def _model_fallback_state(harness):
    h = harness
    _MODEL_FALLBACK_V = h._MODEL_FALLBACK_V
    try:
        _s = _MODEL_FALLBACK_V.get()
        return dict(_s) if isinstance(_s, dict) else None
    except Exception:
        return None

