"""Extracted from gama_harness (_mm_vision_fallback) into gama_core.llm.mm_vision_fallback; live harness context resolved at call time."""


def _mm_vision_fallback(harness, items, prompt, text):
    """MULTIMODAL_FALLBACK_V1: model cannot see the image -> vision/ocr tool -> text into prompt."""
    h = harness
    _describe_image_file = h._describe_image_file
    _tool_dispatch = getattr(h, '_tool_dispatch', None)
    log = h.log
    try:
        import gama_multimodal as _MM

        def _descr(path, pr):
            return _describe_image_file(path, pr)

        def _ocr(path):
            try:
                _r = _tool_dispatch("ocr", {"path": path}) if "_tool_dispatch" in vars(harness) else None
                if isinstance(_r, dict):
                    return str(_r.get("text") or _r.get("say") or "")
                return str(_r or "")
            except Exception:
                return ""

        desc, vias = _MM.fallback_describe(items, _descr, ocr=_ocr, prompt=prompt)
        if not desc:
            return text, []
        log("MULTIMODAL_FALLBACK_V1: %d slika -> tekstualni opis via=%s len=%d (model bez vision)" % (
            len(items), ",".join(vias)[:80], len(desc)))
        return str(text or "") + _MM.build_fallback_block(desc), vias
    except Exception as _e:
        log("MULTIMODAL_FALLBACK_V1 greska: %s" % str(_e)[:140], "warn")
        return text, []

