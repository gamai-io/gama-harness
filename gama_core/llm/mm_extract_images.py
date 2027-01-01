"""Extracted from gama_harness (_mm_extract_images) into gama_core.llm.mm_extract_images; live harness context resolved at call time."""


def _mm_extract_images(harness, body):
    """/chat body -> ({items, errors}, http_code). Nikad ne baci izuzetak."""
    h = harness
    _fs_ok = h._fs_ok
    log = h.log
    try:
        import gama_multimodal as _MM
        return _MM.normalize_images((body or {}).get("images"), fs_ok=_fs_ok,
                                    side_effects=[])
    except Exception as _e:
        log("MULTIMODAL_VALIDATE_V1 greska: %s" % str(_e)[:140], "warn")
        return {"items": [], "errors": []}, 200

