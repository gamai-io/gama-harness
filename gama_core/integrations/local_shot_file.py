"""Extracted from gama_harness (_local_shot_file) into gama_core.integrations.local_shot_file; live harness context resolved at call time."""


def _local_shot_file(harness, w=1280, h=720):
    """LOCAL_SHOT_FAST_V1: brzi lokalni snimak (shot_region 0.26s) -> JPEG u out/."""
    _h = harness
    DATA_DIR = _h.DATA_DIR
    _extract_b64 = _h._extract_b64
    hc = _h.hc
    log = _h.log
    os = _h.os
    time = _h.time
    try:
        import base64 as _b64, io as _io
        _t0 = time.time()
        _r = hc("shot_region 0 0 %d %d" % (int(w), int(h)), timeout=15)
        try:
            log("LOCAL_SHOT_FAST_V1 hc_ms=%d" % int((time.time() - _t0) * 1000))
        except Exception:
            pass
        _b = _extract_b64(_r) or _extract_b64((_r or {}).get("out") if isinstance(_r, dict) else {})
        if not _b:
            _r = hc("screenshot_b64", timeout=15)
            _b = _extract_b64(_r) or _extract_b64((_r or {}).get("out") if isinstance(_r, dict) else {})
        if not _b:
            return ""
        _raw = _b64.b64decode(_b)
        _d = os.path.join(DATA_DIR, "out"); os.makedirs(_d, exist_ok=True)
        _base = "shot_local_%s" % time.strftime("%H%M%S")
        _p = os.path.join(_d, _base + ".jpg")
        try:
            from PIL import Image as _Img
            _im = _Img.open(_io.BytesIO(_raw)).convert("RGB")
            if _im.width > 1280:
                _im = _im.resize((1280, int(_im.height * 1280 / _im.width)))
            _im.save(_p, "JPEG", quality=80, optimize=True)
        except Exception:
            _p = os.path.join(_d, _base + ".png")
            with open(_p, "wb") as _f:
                _f.write(_raw)
        return _p
    except Exception:
        return ""

