"""Extracted from gama_harness (try_fast_qr) into gama_core.fastpath.try_fast_qr; live harness context resolved at call time."""


def try_fast_qr(harness, text):
    """QR_FP_V1: 'make a QR code for X' -> media_qr(X) deterministic (no hallucination)."""
    h = harness
    _fastpath_off = h._fastpath_off
    _folda = h._folda
    _re = h._re
    log = h.log
    media_qr = h.media_qr
    if _fastpath_off():
        return None
    try:
        t = _folda(str(text or "").lower())
        if not _re.search(r"\bqr\b|qr[ -]?kod|qrcode|qr code", t):
            return None
        m = _re.search(r"(https?://\S+)", str(text))
        _txt = m.group(1) if m else ""
        if not _txt:
            m2 = _re.search(r"qr\s*(?:kod|code)?\s*(?:za|od|sa|:)?\s+(.+)$", str(text), _re.I)
            _txt = m2.group(1).strip() if m2 else "example.com"
        r = media_qr(_txt)
        if isinstance(r, dict) and r.get("ok"):
            _p = r.get("path") or r.get("file")
            if _p:
                return {"ok": True, "say": "QR kod napravljen.\n[FILE: %s]\nPreuzmi: /download?path=%s" % (_p, _p), "steps": 1, "fastpath": "qr", "engine": "media", "trajectory": [{"tool": "qr", "args": {"text": _txt}, "ok": True}]}
    except Exception as e:
        try:
            log("try_fast_qr greska: %s" % str(e)[:120])
        except Exception:
            pass
    return None

