"""Extracted from gama_harness (_model_fallback_mark) into gama_core.llm.model_fallback_mark; live harness context resolved at call time."""


def _model_fallback_mark(harness, orig, actual=None):
    h = harness
    _MODEL_FALLBACK_V = h._MODEL_FALLBACK_V
    _model_fallback_target = h._model_fallback_target
    try:
        _MODEL_FALLBACK_V.set({"from": str(orig or ""),
                               "to": str(actual or _model_fallback_target())})
    except Exception:
        pass

