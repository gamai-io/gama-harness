"""Extracted from gama_harness (gama_video_from_image); live harness context resolved at call time."""


def video_from_image(harness, prompt):
    """VIDEO_IMG_FALLBACK_V1: when ComfyUI is unavailable -> image (pollinations) + ffmpeg zoompan mp4."""
    h = harness
    DATA_DIR = h.DATA_DIR
    json = h.json
    os = h.os
    time = h.time
    try:
        import subprocess as _sp
        _img = ""
        # VIDEO_IMG_RETRY_V1: 3 pokusaja (seed) pa CF fallback
        for _att in range(3):
            try:
                import urllib.parse as _up, urllib.request as _ur
                _u = ("https://image.pollinations.ai/prompt/" + _up.quote(str(prompt)[:300]) +
                      "?width=768&height=768&nologo=true&seed=%d" % (int(time.time() * 1000 + _att * 7) % 1000000))
                _raw = _ur.urlopen(_u, timeout=40).read()
                if _raw and len(_raw) > 5000:
                    _d0 = os.path.join(DATA_DIR, "out"); os.makedirs(_d0, exist_ok=True)
                    _img = os.path.join(_d0, "vimg_%d.jpg" % int(time.time()))
                    with open(_img, "wb") as _f:
                        _f.write(_raw)
                    break
            except Exception:
                _img = ""
            time.sleep(1.5)
        if not _img:
            for _model in ("pollinations", "cf"):
                try:
                    _g = _sp.run(["gama-media", "img", str(prompt), "--model", _model, "--json"],
                                 capture_output=True, text=True, timeout=60)
                    _j = json.loads((_g.stdout or "{}").strip().splitlines()[-1] or "{}")
                    _img = str(_j.get("path") or "")
                    if _img and os.path.isfile(_img):
                        break
                except Exception:
                    _img = ""
        if not _img or not os.path.isfile(_img):
            try:
                from PIL import Image as _I2, ImageDraw as _ID2
                _d1 = os.path.join(DATA_DIR, "out"); os.makedirs(_d1, exist_ok=True)
                _img = os.path.join(_d1, "vimg_ph_%d.jpg" % int(time.time()))
                _im2 = _I2.new("RGB", (768, 768))
                _dr = _ID2.Draw(_im2)
                for _y in range(768):
                    _c = (int(20 + _y / 6), int(40 + _y / 5), int(90 + _y / 4))
                    _dr.line([(0, _y), (768, _y)], fill=_c)
                _dr.text((30, 700), "GAMA video placeholder: " + str(prompt)[:60], fill=(235, 240, 245))
                _im2.save(_img, "JPEG", quality=85)
            except Exception:
                _img = ""
        if not _img or not os.path.isfile(_img):
            return {"ok": False, "err": "video: no image even for placeholder"}
        _d = os.path.join(DATA_DIR, "out")
        os.makedirs(_d, exist_ok=True)
        _mp4 = os.path.join(_d, "vid_%d.mp4" % int(time.time()))
        _vf = ("scale=640:-2,zoompan=z='min(zoom+0.0015,1.25)':d=125:s=640x640:fps=25,"
               "format=yuv420p")
        _r = _sp.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", _img, "-t", "5",
                      "-vf", _vf, "-c:v", "libx264", "-preset", "veryfast", "-movflags", "+faststart", _mp4],
                     capture_output=True, text=True, timeout=120)
        if _r.returncode == 0 and os.path.isfile(_mp4) and os.path.getsize(_mp4) > 1000:
            return {"ok": True, "file": _mp4, "bytes": os.path.getsize(_mp4),
                    "file_marker": "[FILE: %s]" % _mp4,
                    "say": "Video (5s, slika + zoom) napravljen.\n[FILE: %s]" % _mp4,
                    "download": "/download?path=" + _mp4, "via": "image+ffmpeg"}
        return {"ok": False, "err": "ffmpeg video: %s" % str(_r.stderr or "")[:140]}
    except Exception as _e:
        return {"ok": False, "err": "video fallback: %s" % str(_e)[:140]}


