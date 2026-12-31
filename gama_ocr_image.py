"""Extracted from gama_harness (gama_ocr_image); live harness context resolved at call time."""


def ocr_image(harness, b64_or_path, lang="bos+eng", psm=11):
    h = harness
    _OCR_REMOTE = h._OCR_REMOTE
    _fs_ok = h._fs_ok
    _re = h._re
    os = h.os
    requests = h.requests
    time = h.time
    if requests is None:
        return {"ok": False, "err": "requests is not installed"}
    import base64 as _b64
    b64 = ""
    if b64_or_path and os.path.exists(str(b64_or_path)) and _fs_ok(str(b64_or_path)):
        with open(b64_or_path, "rb") as f:
            b64 = _b64.b64encode(f.read()).decode()
    else:
        b64 = str(b64_or_path or "")
    for u in ("http://127.0.0.1:8045/ocr",):
        if time.time() < _OCR_REMOTE["bad_until"]:
            break
        try:
            r = requests.post(u, json={"img_b64": b64, "lang": lang, "psm": psm}, timeout=8)
            if r.ok:
                j = r.json() or {}
                if j.get("items"):
                    _otxt = str(j.get("text", "") or "")
                    _oclean = _re.sub(r"\s*\|\s*", " ", _otxt).strip()  # OCR_TEXT_CLEAN_V1: "GAMA | OCR" -> "GAMA OCR"
                    return {"ok": True, "text": (_oclean or _otxt), "raw_text": _otxt,
                            "count": len(j.get("items", []))}
        except Exception:
            continue
    else:
        _OCR_REMOTE["bad_until"] = time.time() + 120
    try:
        import base64 as _b64l
        import subprocess as _spl
        import tempfile as _tfl
        _raw = _b64l.b64decode(_re.sub(r"\s+", "", b64)) if b64 else b""
        if _raw:
            _fd, _lp = _tfl.mkstemp(suffix=".png")
            with os.fdopen(_fd, "wb") as _lf:
                _lf.write(_raw)
            try:
                _pr = _spl.run(["tesseract", _lp, "stdout", "-l", lang], capture_output=True,
                               text=True, timeout=120)
                _lt = (_pr.stdout or "").strip()
                if _lt:
                    return {"ok": True, "text": _lt, "via": "local_tesseract",
                            "count": len(_lt.split())}
            finally:
                try:
                    os.unlink(_lp)
                except Exception:
                    pass
    except Exception:
        pass
    return {"ok": False, "err": "ocr nedostupan"}


