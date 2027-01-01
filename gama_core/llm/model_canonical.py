"""Extracted from gama_harness (_model_canonical) into gama_core.llm.model_canonical; live harness context resolved at call time."""


def _model_canonical(harness):
    h = harness
    CONFIG = h.CONFIG
    try:
        return (str(CONFIG.get("model_canonical") or CONFIG.get("model") or "deepseek-flash").strip()
                or "deepseek-flash")
    except Exception:
        return "deepseek-flash"

