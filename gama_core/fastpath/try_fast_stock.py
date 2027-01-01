"""Extracted from gama_harness (try_fast_stock) into gama_core.fastpath.try_fast_stock; live harness context resolved at call time."""


def try_fast_stock(harness, text):
    h = harness
    _artikal_full = h._artikal_full
    _artikal_say = h._artikal_say
    _biz_fp_allowed = h._biz_fp_allowed
    _business_signal = h._business_signal
    _folda = h._folda
    _re = h._re
    _typo_fix = h._typo_fix
    if not _business_signal(text):  # BIZ_GATE_V1
        return None
    """B2B_STOCK_V1: 'ima li <sifra> na stanju / stanje <sifra>' -> SQL mat+zal (~0.3s)."""
    if not _biz_fp_allowed():  # GAMA_PROFILE_V1
        return None
    try:
        _t = _folda(_typo_fix(str(text or "")).lower())
        if not _re.search(r"(na stanju|\bstanj|\bzalih|\blager|\bima li)", _t):
            return None
        _cands = _re.findall(r'\b([A-Za-z]{1,6}\d[\w./-]{1,14})\b', str(text))
        if not _cands:
            _mm = _re.search(r'(?:sifr[aeu]|sifru|sifra|kod)\s*[:\-]?\s*([A-Za-z0-9][\w./-]{2,15})', str(text), _re.I)
            _cands = [_mm.group(1)] if _mm else []
        if not _cands:  # STOCK_NUMERIC_CODE_V1 (2026-11-12): cisto-brojcana sifra (npr. 9031008)
            _nums = [n for n in _re.findall(r'\b\d{4,10}\b', str(text))
                     if not _re.fullmatch(r'(?:19|20)\d{2}', n)]
            _cands = _nums
        _cands = [c for c in _cands if c.lower() not in ("pdv", "bih", "appdb", "appdb2", "km")]
        if not _cands:
            return None
        _rows = _artikal_full(_cands[0])
        if not _rows:
            return None
        return {"ok": True, "say": _artikal_say(_rows, [_cands[0].upper()], naslov="Artikal (appdb)"),
                "steps": 0, "engine": "db", "fastpath": "stock"}
    except Exception:
        return None

