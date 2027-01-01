"""Extracted from gama_harness (_model_state) into gama_core.llm.model_state; live harness context resolved at call time."""


def _model_state(harness):
    h = harness
    _MODEL_STATE = h._MODEL_STATE
    _MODEL_STATE_LOCK = h._MODEL_STATE_LOCK
    try:
        with _MODEL_STATE_LOCK:
            return dict(_MODEL_STATE)
    except Exception:
        return {"actual": "", "ts": 0.0, "calls": 0}

