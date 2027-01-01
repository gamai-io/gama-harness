"""Extracted from gama_harness (gama_sc_file_from_result); live harness context resolved at call time."""


def sc_file_from_result(harness, res, prefix="file"):
    h = harness
    os = h.os
    time = h.time
    try:
        if not isinstance(res, dict):
            return ""
        _cands = []
        for _k in ("file", "path", "out_file", "filename"):
            if isinstance(res.get(_k), str) and res.get(_k):
                _cands.append(res.get(_k))
        _o = res.get("out")
        if isinstance(_o, dict):
            for _k in ("file", "path", "filename"):
                if isinstance(_o.get(_k), str) and _o.get(_k):
                    _cands.append(_o.get(_k))
        for _c in _cands:
            try:
                if _c and os.path.isfile(_c):
                    return _c
            except Exception:
                pass
        _b64 = ""
        for _src in (res, _o if isinstance(_o, dict) else {}):
            for _k in ("jpg_b64", "png_b64", "b64", "image_b64"):
                if isinstance(_src.get(_k), str) and _src.get(_k):
                    _b64 = _src.get(_k)
                    break
            if _b64:
                break
        if _b64:
            try:
                import base64 as _b64m
                _b64 = _b64.split(",", 1)[-1]
                _dir = "/tmp"
                os.makedirs(_dir, exist_ok=True)
                _ext = "jpg" if "jpg" in str(prefix).lower() else "png"
                _fp = os.path.join(_dir, "%s_%s.%s" % (prefix, time.strftime("%Y%m%d_%H%M%S"), _ext))
                with open(_fp, "wb") as _f:
                    _f.write(_b64m.b64decode(_b64))
                return _fp
            except Exception:
                pass
    except Exception:
        pass
    return ""


