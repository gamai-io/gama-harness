"""Extracted from gama_harness (_model_fallback_default) into gama_core.llm.model_fallback_default; live harness context resolved at call time."""


def _model_fallback_default(harness):
    h = harness
    _REQ_FALLBACK_MODEL_V = h._REQ_FALLBACK_MODEL_V
    os = h.os
    try:
        _rf = _REQ_FALLBACK_MODEL_V.get()
        if _rf:
            return str(_rf).strip()
    except Exception:
        pass
    try:
        return str(os.environ.get("GAMA_FALLBACK_MODEL", "deepseek/deepseek-flash") or "deepseek/deepseek-flash").strip()
    except Exception:
        return "deepseek/deepseek-flash"

