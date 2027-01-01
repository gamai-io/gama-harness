"""Extracted from gama_harness (_mm_apply_to_messages) into gama_core.llm.mm_apply_to_messages; live harness context resolved at call time."""


def _mm_apply_to_messages(harness, messages, model=None):
    """MULTIMODAL_ATTACH_V1: image_url block in the last user message IF the model can see images.
    Returns (messages, via). For a non-vision model does not touch messages (fallback is already in the text)."""
    h = harness
    CONFIG = h.CONFIG
    _mm_images_get = h._mm_images_get
    _model_override_get = h._model_override_get
    _req_model_get = h._req_model_get
    _shrink_b64 = h._shrink_b64
    log = h.log
    _it = _mm_images_get()
    if not _it:
        return messages, ""
    try:
        import gama_multimodal as _MM
    except Exception:
        return messages, ""
    _m = str(model or "")
    try:
        _m = _m or _model_override_get() or _req_model_get() or str(CONFIG.get("model") or "")
    except Exception:
        pass
    if not _MM.model_supports_vision(_m):
        return messages, "fallback"
    try:
        out, n, total = _MM.attach_to_messages(messages, _it, shrink_b64=_shrink_b64)
    except Exception as _e:
        log("MULTIMODAL_ATTACH_V1 greska: %s" % str(_e)[:140], "warn")
        return messages, ""
    if n:
        log("MULTIMODAL_ATTACH_V1: %d slika inline u user poruku (%.1f KB b64, model=%s)" % (
            n, total / 1024.0, _m[:60]))
        return out, "inline"
    return messages, ""

