"""Extracted from gama_harness (_pollinations_image) into gama_core.media.pollinations_image; live harness context resolved at call time."""


def _pollinations_image(harness, prompt, w=768, h=768):
    """POLLINATIONS_IMG_V1: direct image generation (no CLI/env dependencies)."""
    _h = harness
    DATA_DIR = _h.DATA_DIR
    os = _h.os
    time = _h.time
    try:
        import urllib.parse as _up, urllib.request as _ur
        _u = ("https://image.pollinations.ai/prompt/" + _up.quote(str(prompt)[:300]) +
              "?width=%d&height=%d&nologo=true&seed=%d" % (int(w), int(h), int(time.time()) % 100000))
        _raw = _ur.urlopen(_u, timeout=12).read()
        if _raw and len(_raw) > 5000:
            _d = os.path.join(DATA_DIR, "out"); os.makedirs(_d, exist_ok=True)
            _fp = os.path.join(_d, "img_%d.jpg" % int(time.time()))
            with open(_fp, "wb") as _f:
                _f.write(_raw)
            return {"ok": True, "path": _fp, "file": _fp, "bytes": len(_raw), "via": "pollinations"}
    except Exception:
        pass
    return {}

