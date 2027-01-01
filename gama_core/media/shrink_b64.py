"""Extracted from gama_harness (_shrink_b64) into gama_core.media.shrink_b64; live harness context resolved at call time."""


def _shrink_b64(harness, b64, max_px=1024):
    h = harness
    try:
        import base64 as _bb, io as _io
        from PIL import Image
        im = Image.open(_io.BytesIO(_bb.b64decode(b64))).convert("RGB")
        w, hh = im.size
        sc = min(1.0, float(max_px) / float(max(w, hh) or 1))
        if sc < 1.0:
            im = im.resize((max(1, int(w * sc)), max(1, int(hh * sc))))
        o = _io.BytesIO(); im.save(o, "JPEG", quality=80)
        return _bb.b64encode(o.getvalue()).decode("ascii")
    except Exception:
        return b64

