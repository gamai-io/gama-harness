"""Extracted from gama_harness (_model_same) into gama_core.llm.model_same; live harness context resolved at call time."""


def _model_same(harness, a, b):
    """MODEL_SAME_V1 (2026-11-22): whether two ids are the same model (alias/map/provider)."""
    h = harness
    MODEL_ALIASES = h.MODEL_ALIASES
    try:
        _a = str(a or "").strip().lower()
        _b = str(b or "").strip().lower()
        if not _a or not _b:
            return False
        _ca = str(MODEL_ALIASES.get(_a, _a)).lower()
        _cb = str(MODEL_ALIASES.get(_b, _b)).lower()
        if _a == _b or _ca == _cb:
            return True
        return (_ca in _b) or (_cb in _a) or (_a in _cb) or (_b in _ca)
    except Exception:
        return False

