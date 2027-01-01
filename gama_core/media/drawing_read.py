"""Extracted from gama_harness (_drawing_read) into gama_core.media.drawing_read; live harness context resolved at call time."""


def _drawing_read(harness, path):
    """ENG_DRAWING_READ_V1: OCR + basic image statistics (drawings, scans) without network."""
    h = harness
    try:
        import subprocess as _sp
        out = {"ok": True, "path": str(path)}
        try:
            from PIL import Image as _Im
            im = _Im.open(path)
            out["size"] = list(im.size)
            out["mode"] = im.mode
            g = im.convert("L")
            px = list(g.getdata())
            out["mean_luma"] = round(sum(px) / max(1, len(px)), 1)
            out["dark_pct"] = round(100.0 * sum(1 for v in px if v < 80) / max(1, len(px)), 2)
        except Exception as _pe:
            out["image_err"] = str(_pe)[:160]
        try:
            r = _sp.run(["tesseract", str(path), "stdout"], capture_output=True, text=True, timeout=90)
            out["ocr"] = (r.stdout or "")[:12000]
            if r.returncode != 0:
                out["ocr_err"] = (r.stderr or "")[:200]
        except Exception as _oe:
            out["ocr_err"] = str(_oe)[:160]
        return out
    except Exception as e:
        return {"ok": False, "err": "drawing_read: %s" % str(e)[:200]}

