"""Extracted from gama_harness (_extract_b64) into gama_core.media.extract_b64; live harness context resolved at call time."""


def _extract_b64(harness, res):
    h = harness
    if not isinstance(res, dict):
        return ""
    for k in ("png_b64", "b64", "image_b64", "image", "data", "jpeg_b64", "jpg_b64", "img_b64"):
        v = res.get(k)
        if isinstance(v, str) and len(v) > 32:
            if v.startswith("data:"):
                return v.split(",", 1)[1] if "," in v else ""
            return v
    return ""

