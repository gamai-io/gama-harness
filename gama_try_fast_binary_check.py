"""Extracted from gama_harness (gama_try_fast_binary_check); live harness context resolved at call time."""


def try_fast_binary_check(harness, text):
    """BINARY_CHECK_V1 (2026-11-28): "read <binary file>" -> immediate exact answer.

    Proof: robust task 3 (PNG) -> 12 steps, max_steps, "I didn't finish"; model tries to read
    as text. Detection: NUL byte in first 8 KB or >30% non-printable.
    """
    h = harness
    _TL_FAST = h._TL_FAST
    _re = h._re
    log = h.log
    os = h.os
    if getattr(_TL_FAST, "off", None) is True:
        return None
    try:
        _t = str(text or "")
        if not _re.search(r"(?i)(procitaj|citaj|otvori|pokazi|sadrzaj|sta pise)", _t):
            return None
        _paths = [p.rstrip("?.,;:!") for p in _re.findall(r"(/[^\s,;:()\[\]'\"]+)", _t)]
        _paths = [p for p in _paths if os.path.isfile(p)]
        if not _paths:
            return None
        _fp = _paths[0]
        try:
            _sz = os.path.getsize(_fp)
            with open(_fp, "rb") as _f:
                _head = _f.read(8192)
        except Exception:
            return None
        if not _head:
            return None
        _nul = b"\x00" in _head
        _ctrl = sum(1 for _b in _head if _b < 9 or (_b > 13 and _b < 32)) / max(1, len(_head))
        _kind = ""
        if _head[:8] == b"\x89PNG\r\n\x1a\n":
            _kind = "PNG slika"
        elif _head[:3] == b"\xff\xd8\xff":
            _kind = "JPEG slika"
        elif _head[:4] == b"PK\x03\x04":
            _kind = "ZIP/DOCX/XLSX arhiv"
        elif _head[:4] == b"%PDF":
            return None  # PDF has its own path (pdf_ops)
        if not (_nul or _ctrl > 0.30 or _kind):
            return None
        _k = _kind or "binary file"
        _say = ("**`%s`** je **%s** (%d bajtova) — ne može se čitati kao tekst."
                % (os.path.basename(_fp), _k, _sz))
        log("BINARY_CHECK_V1: %s -> %s (%d B)" % (os.path.basename(_fp), _k, _sz))
        return {"ok": True, "say": _say, "steps": 1, "engine": "binary_check", "fastpath": "binary_check",
                "verified": True,
                "proof": {"verified": True, "checks": ["magic/byte scan"], "edited": [],
                          "note": "%s %d B" % (_k, _sz)}}
    except Exception as _bce:
        try:
            log("BINARY_CHECK_V1 greska: %s" % str(_bce)[:100])
        except Exception:
            pass
        return None


