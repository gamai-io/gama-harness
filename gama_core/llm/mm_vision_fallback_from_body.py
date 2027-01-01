"""Extracted from gama_harness (_mm_vision_fallback_from_body) into gama_core.llm.mm_vision_fallback_from_body; live harness context resolved at call time."""


def _mm_vision_fallback_from_body(harness, items, prompt, text):
    """MULTIMODAL_FALLBACK_V1 input from /chat: for each image try the vision/ocr tool and insert the description.

    Returns (new_text, vias). Without a description returns (text, []) -> model gets only the question.
    """
    h = harness
    _mm_vision_fallback = h._mm_vision_fallback
    log = h.log
    if not items:
        return text, []
    _new, _vias = _mm_vision_fallback(items, prompt, text)
    if _vias:
        log("MULTIMODAL_FALLBACK_V1: model bez vision -> %d opis(a) u prompt za sid" % len(_vias))
    return _new, _vias

