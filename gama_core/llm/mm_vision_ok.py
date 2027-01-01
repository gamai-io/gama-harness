"""Extracted from gama_harness (_mm_vision_ok) into gama_core.llm.mm_vision_ok; live harness context resolved at call time."""


def _mm_vision_ok(harness, model):
    """Vision capability za model (best-effort; lista u gama_multimodal)."""
    h = harness
    try:
        import gama_multimodal as _MM
        return _MM.model_supports_vision(model)
    except Exception:
        return False

