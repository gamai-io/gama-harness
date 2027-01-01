"""Extracted from gama_harness (_capture_hc_shot) into gama_core.integrations.capture_hc_shot; live harness context resolved at call time."""


def _capture_hc_shot(harness, node, timeout=90):
    """HC_SHOT_FILE_V1 (2026-11-23): screenshot_b64 -> file in out/ (+ JPEG if large), return the path."""
    h = harness
    DATA_DIR = h.DATA_DIR
    _extract_b64 = h._extract_b64
    _is_local_target = h._is_local_target
    fleet_hc = h.fleet_hc
    hc = h.hc
    os = h.os
    time = h.time
    try:
        import base64 as _b64, io as _io
        _t0 = time.time()
        try:
            if _is_local_target(node):
                _r = hc("screenshot_b64", timeout=timeout)
            else:
                _r = fleet_hc(node, "screenshot_b64", timeout=timeout)
        except Exception as _e:
            return {"ok": False, "err": "shot: %s" % str(_e)[:120], "node": node}
        _od = _r.get("out") if isinstance(_r, dict) else None
        _b = _extract_b64(_od or {}) or _extract_b64(_r or {})
        if not _b:
            _er = str((_r or {}).get("err") or (_od.get("err") if isinstance(_od, dict) else "") or "no image")[:120]
            return {"ok": False, "err": _er, "node": node}
        _raw = _b64.b64decode(_b)
        _d = os.path.join(DATA_DIR, "out")
        os.makedirs(_d, exist_ok=True)
        _base = "shot_%s_%s" % (str(node).replace("/", "_"), time.strftime("%H%M%S"))
        _png = os.path.join(_d, _base + ".png")
        with open(_png, "wb") as _f:
            _f.write(_raw)
        _small = _png
        try:  # smanji za chat/vision (max 1600px, JPEG)
            from PIL import Image as _Img
            _im = _Img.open(_io.BytesIO(_raw)).convert("RGB")
            if _im.width > 1600:
                _im = _im.resize((1600, int(_im.height * 1600 / _im.width)))
            _jp = os.path.join(_d, _base + ".jpg")
            _im.save(_jp, "JPEG", quality=82, optimize=True)
            _small = _jp
        except Exception:
            pass
        return {"ok": True, "node": node, "path": _small, "png": _png,
                "bytes": os.path.getsize(_small), "ms": int((time.time() - _t0) * 1000),
                "say": "Screenshot sa %s: %s (%d B)" % (node, _small, os.path.getsize(_small))}
    except Exception as _e:
        return {"ok": False, "err": "shot: %s" % str(_e)[:120], "node": node}

