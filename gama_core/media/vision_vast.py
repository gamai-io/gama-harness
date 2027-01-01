"""Extracted from gama_harness (_vision_vast) into gama_core.media.vision_vast; live harness context resolved at call time."""


def _vision_vast(harness, prompt, b64, timeout=60):
    """VISION_local_VL_V1 (2026-11-14): vision via our local-vl (8-bit, L40S :8102 via :18090)."""
    h = harness
    log = h.log
    os = h.os
    if not b64:
        return {}
    try:
        import base64 as _b64m, tempfile as _tf
        raw = b64.split(",", 1)[1] if b64.startswith("data:") else b64
        data = _b64m.b64decode(raw)
        fd, fp = _tf.mkstemp(suffix=".png")
        os.write(fd, data); os.close(fd)
        try:
            import gama_multimedia as _GM
            txt = _GM.analyze_image(fp, prompt or "Opiši šta je na slici.")
        finally:
            try: os.unlink(fp)
            except Exception: pass
        if txt and not txt.startswith("["):
            return {"ok": True, "message": {"content": txt}, "via": "local-vl"}
    except Exception as _e:
        log("VISION_local_VL_V1: %s" % str(_e)[:100])
    return {}

