"""Extracted from gama_harness (_eyes_shrink) into gama_core.media.eyes_shrink; live harness context resolved at call time."""


def _eyes_shrink(harness, jpg, w=960, q=60):
    """EYES_SHRINK_V1: harness-side downsample (when node returns a large frame). Best-effort."""
    h = harness
    try:
        if not jpg or (len(jpg) < 120 * 1024):
            return jpg
        import io as _io
        from PIL import Image
        im = Image.open(_io.BytesIO(jpg)).convert("RGB")
        if im.width > int(w):
            im = im.resize((int(w), int(im.height * int(w) / im.width)))
        buf = _io.BytesIO()
        im.save(buf, "JPEG", quality=int(q))
        out = buf.getvalue()
        return out if out else jpg
    except Exception:
        return jpg

