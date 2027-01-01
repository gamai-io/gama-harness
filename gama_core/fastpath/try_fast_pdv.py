"""Extracted from gama_harness (gama_try_fast_pdv); live harness context resolved at call time."""


def try_fast_pdv(harness, text):
    """PDV 17% deterministic: one amount or more + table (no LLM)."""
    h = harness
    _fmt_sr = h._fmt_sr
    _num_sr = h._num_sr
    _turn_allows = h._turn_allows
    try:
        if not _turn_allows("math.pdv", text):
            return None
        import re as _rr
        from decimal import Decimal as _D, ROUND_HALF_UP as _RH
        t = text if isinstance(text, str) else str(text or "")
        if _rr.search(r"(?i)(/tmp/|workspace/|\.py\b|procitaj|pro\u010ditaj|fajl|nije\s+mijenjan|\bread\b)", t):
            return None
        _rm = _rr.search(r"pdv\s*(\d+(?:[.,]\d+)?)\s*%", t, _rr.I)
        if not _rm:
            return None
        rate = _num_sr(_rm.group(1))
        if rate <= 0:
            return None
        _tail = t[_rm.end():]
        _am = _rr.search(r"(?i)(?:na|od)\s*(?:neto\s*)?(.*)$", _tail)
        if not _am:
            return None
        _amounts = []
        for _x in _rr.findall(r"\d[\d.,]*", _am.group(1)):
            try:
                _v = _num_sr(_x)
            except Exception:
                continue
            if _v <= 0:
                continue
            if _v == rate:
                continue
            _amounts.append(_v)
        _amounts = list(dict.fromkeys(_amounts))[:8]
        if not _amounts:
            return None
        _rows = []
        _tpdv = _D("0"); _ttot = _D("0")
        for _net in _amounts:
            _p = (_net * rate / _D("100")).quantize(_D("0.01"), rounding=_RH)
            _u = (_net + _p).quantize(_D("0.01"), rounding=_RH)
            _tpdv += _p; _ttot += _u
            _rows.append((_net, _p, _u))
        if len(_amounts) == 1:
            return {"ok": True, "say": str(_rows[0][2]), "steps": 1, "engine": "fast-pdv",
                    "fastpath": "pdv", "trajectory": [{"tool": "pdv_math", "ok": True,
                    "args": {"neto": str(_amounts[0]), "stopa": str(rate)}}]}
        _lines = ["| Osnovica (KM) | PDV %s%% (KM) | Ukupno s PDV-om (KM) |" % str(rate).rstrip("0").rstrip("."),
                  "|---:|---:|---:|"]
        for _n, _p, _u in _rows:
            _lines.append("| %s | %s | %s |" % (_fmt_sr(_n), _fmt_sr(_p), _fmt_sr(_u)))
        _lines.append("| **Ukupno** | **%s** | **%s** |" % (_fmt_sr(_tpdv), _fmt_sr(_ttot)))
        return {"ok": True, "say": "\n".join(_lines), "steps": 1, "engine": "fast-pdv",
                "fastpath": "pdv_multi",
                "trajectory": [{"tool": "pdv_math", "ok": True, "args": {"rate": str(rate),
                                 "amounts": [str(x) for x in _amounts]}}]}
    except Exception:
        return None


