"""Extracted from gama_harness (try_fast_capital_pct) into gama_core.fastpath.try_fast_capital_pct; live harness context resolved at call time."""


def try_fast_capital_pct(harness, text):
    """CAPITAL_PCT_V1: 'glavni grad X' (+ 'Y% od Z') — 0 LLM, <1ms."""
    h = harness
    _CAPITALS = h._CAPITALS
    _folda = h._folda
    _re = h._re
    try:
        t = _folda(str(text or "").lower())
        if "glavni grad" not in t:
            return None
        if _re.search(r"\b(zapamti|zapisi|zabiljezi|memorisi|sacuvaj|sačuvaj)\b", t):
            return None
        if _re.search(r"(?i)\b(?:juzn\w*|sjevern\w*|latinsk\w*)\s+amerik\w*", t):
            return None
        _hits = []
        for k, v in _CAPITALS.items():
            if _re.search(k, t):
                _hits.append(v)
        _hits = list(dict.fromkeys(_hits))
        if len(_hits) != 1:
            return None
        cap = _hits[0]
        _pm = _re.search(r'(\d+(?:[.,]\d+)?)\s*%\s*(?:od|of)\s*(\d+(?:[.,]\d+)?)', str(text or ""))
        if not _pm:
            return {"ok": True, "say": "Glavni grad: **%s**" % cap, "steps": 0, "fastpath": "capital"}
        from decimal import Decimal as _D, ROUND_HALF_UP as _RH
        _pc = _D(_pm.group(1).replace(",", ".")); _am = _D(_pm.group(2).replace(",", "."))
        _v = (_am * _pc / _D(100)).quantize(_D("0.01"), rounding=_RH)
        if _re.search(r'\bCITY=|\bVAT=', str(text or ""), _re.I):
            return {"ok": True, "say": "CITY=%s;VAT=%s" % (cap, _v), "steps": 0, "fastpath": "capital_pct"}
        return {"ok": True, "say": "Glavni grad: **%s**; %s%% od %s = **%s**" % (cap, _pm.group(1), _pm.group(2), _v),
                "steps": 0, "fastpath": "capital_pct"}
    except Exception:
        return None

