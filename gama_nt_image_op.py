"""Extracted from gama_harness (gama_nt_image_op); live harness context resolved at call time."""


def nt_image_op(harness, args):
    """IMAGE_OP_TOOL_V1: PIL resize|crop|rotate|thumb|convert (out u /tmp)."""
    h = harness
    _nt_in_roots = h._nt_in_roots
    _nt_out_dir = h._nt_out_dir
    os = h.os
    time = h.time
    _p = str(args.get("path") or "").strip()
    p = _nt_in_roots(_p)
    if not p or not os.path.isfile(p):
        return {"ok": False, "code": (403 if not p else 404), "err": "image not allowed or does not exist: %s" % _p}
    action = str(args.get("action") or "thumb").strip().lower()
    if action not in ("resize", "crop", "rotate", "thumb", "convert"):
        return {"ok": False, "err": "action: resize|crop|rotate|thumb|convert"}
    try:
        from PIL import Image
    except Exception as _e:
        return {"ok": False, "err": "PIL: %s" % str(_e)[:150]}

    def _int(name, default=0):
        try:
            return int(args.get(name) if args.get(name) is not None else default)
        except Exception:
            return default

    _nt_out_dir()
    _out = str(args.get("out") or "").strip()
    if not _out:
        _ext = os.path.splitext(p)[1].lower() or ".png"
        if action == "convert":
            _ext = ".png"
        _out = os.path.join("/tmp", "img_%s_%d%s" % (action, int(time.time() * 1000), _ext))
    outp = _nt_in_roots(_out, create=True)
    if not outp:
        return {"ok": False, "code": 403, "err": "out not allowed: %s" % _out}
    try:
        im = Image.open(p)
        im.load()
        _orig = list(im.size)
        if action == "resize":
            _w, _h = _int("w"), _int("h")
            if _w <= 0 and _h <= 0:
                return {"ok": False, "err": "resize trazi w i/ili h"}
            if _w <= 0:
                _w = max(1, int(_orig[0] * (_h / float(_orig[1]))))
            if _h <= 0:
                _h = max(1, int(_orig[1] * (_w / float(_orig[0]))))
            im = im.resize((_w, _h), Image.LANCZOS)
        elif action == "thumb":
            _w, _h = _int("w", 320), _int("h", 320)
            im = im.copy()
            im.thumbnail((max(1, _w), max(1, _h)), Image.LANCZOS)
        elif action == "crop":
            _x, _y, _w, _h = _int("x"), _int("y"), _int("w"), _int("h")
            if _w <= 0 or _h <= 0:
                return {"ok": False, "err": "crop trazi x,y,w,h"}
            im = im.crop((_x, _y, _x + _w, _y + _h))
        elif action == "rotate":
            _ang = _int("angle", _int("w"))
            if not _ang:
                return {"ok": False, "err": "rotate trazi angle (ili w)"}
            im = im.rotate(_ang, expand=True)
        _fmt = (os.path.splitext(outp)[1].lstrip(".") or "PNG").upper()
        if _fmt == "JPG":
            _fmt = "JPEG"
        if _fmt == "JPEG" and im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        im.save(outp, format=_fmt)
        sz = os.path.getsize(outp)
        return {"ok": True, "path": outp, "action": action, "format": _fmt,
                "from": _orig, "width": im.size[0], "height": im.size[1], "bytes": sz}
    except Exception as _e:
        return {"ok": False, "err": "image_op %s: %s" % (action, str(_e)[:200])}


