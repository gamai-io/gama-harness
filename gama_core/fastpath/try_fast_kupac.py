"""Extracted from gama_harness (try_fast_kupac) into gama_core.fastpath.try_fast_kupac; live harness context resolved at call time."""


def try_fast_kupac(harness, text):
    h = harness
    _biz_fp_allowed = h._biz_fp_allowed
    _business_signal = h._business_signal
    _folda = h._folda
    _local_sql = h._local_sql
    _ponuda_has_items_hint = h._ponuda_has_items_hint
    _re = h._re
    _typo_fix = h._typo_fix
    if not _business_signal(text):  # BIZ_GATE_V1
        return None
    """B2B_KUPAC_V1: 'nađi kupca X' -> SQL customers odmah (~0.3s)."""
    if not _biz_fp_allowed():  # GAMA_PROFILE_V1
        return None
    try:
        _raw = _typo_fix(str(text or ""))
        if _re.search(r"(?i)\b(?:iz\s+teksta|izvuci|extract|tekst\s*:)\b", _raw):
            return None
        _t = _folda(_raw.lower())
        if _re.search(r"\b(ponud|predracun)\w*\b", _t):
            return None
        if (not _re.search(r'\b(kupac|kupca|kupci|komitent|nadi|nadji|na\u0111i|trazi|tra\u017ei)\b', _t)) or (_re.search(r'\bipak\b', _t) and _ponuda_has_items_hint(text)) or _re.search(r'\b(koliko|broj|count|faktur)\w*', _t):
            return None
        _m = _re.search(r'(?:kupac|kupca|komitent)\s*[:\-]?\s*([^\n,;]{3,40})', str(text), _re.I)
        if not _m:
            return None
        _q = _m.group(1).strip().strip('"?')
        _q = _re.sub(r'\b(mi|molim|te|daj|pronadji|prona\u0111i)\b', '', _q, flags=_re.I).strip()
        if len(_q) < 2:
            return None
        _toks = [x for x in _re.split(r'\s+', _q) if len(x) >= 3]
        _term = _toks[0] if _toks else _q   # KUPAC_FIRST_TOKEN_V1: 'IVEX USORA' -> trazi IVEX
        _sql = ("SELECT TOP 3 konto, naziv, mjesto, matbroj, telefon, mobitel FROM customers "
                "WHERE naziv LIKE %s COLLATE Latin1_General_CI_AI")
        _r = _local_sql(_sql % ("'%" + _term.replace("'", "''") + "%'"), "appdb")
        _rows = ((_r or {}).get("rows") or []) if isinstance(_r, dict) else []
        if not _rows:
            return None
        _out = ["**Kupac iz baze (appdb):**"]
        for _rw in _rows:
            _out.append("- **%s** · konto **%s** · %s · matbr %s · tel %s" % (_rw[1], _rw[0], _rw[2] or "-", _rw[3] or "-", (_rw[5] or _rw[4] or "-")))
        return {"ok": True, "say": "\n".join(_out), "steps": 0, "fastpath": "kupac"}
    except Exception:
        return None

