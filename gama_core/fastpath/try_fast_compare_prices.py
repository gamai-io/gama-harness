"""Extracted from gama_harness (try_fast_compare_prices) into gama_core.fastpath.try_fast_compare_prices; live harness context resolved at call time."""


def try_fast_compare_prices(harness, text):
    """COMPARE_PRICES_V1: 'uporedi cijene XHD211 i XHD113' -> SQL za oba, tabela + razlika."""
    h = harness
    _artikal_full = h._artikal_full
    _re = h._re
    try:
        _t = str(text or "")
        if not _re.search(r"(?i)(cijen|uporedi|poredi|razlik|price)", _t):
            return None
        _skus = []
        for _m in _re.finditer(r"\b([A-Za-z]{2,8}\s?\d{2,6})\b", _t):
            _s = _m.group(1).replace(" ", "").upper()
            if _s not in _skus:
                _skus.append(_s)
        if len(_skus) < 2:
            return None
        _rows = []
        for _s in _skus[:6]:
            _r = _artikal_full(_s.lower())
            if _r:
                _rows.append(_r[0])
        if len(_rows) < 2:
            return None
        _lines = ["**Poređenje cijena (appdb):**", "", "| sifra | naziv | VPC | MPC | stanje |", "|---|---|---|---|---|"]
        for _r in _rows:
            _lines.append("| %s | %s | %.2f | %.2f | %s |" % (_r[0], _r[1], _r[2], _r[3], _r[5]))
        if len(_rows) >= 2:
            _lo = min(_rows, key=lambda x: x[3])
            _hi = max(_rows, key=lambda x: x[3])
            _lines.append("")
            if (_hi[3] - _lo[3]) < 0.01:
                _lines.append("**MPC je isti:** %.2f KM za sve stavke." % _lo[3])
            else:
                _lines.append("**Najjeftiniji MPC:** %s (%.2f) — **najskuplji:** %s (%.2f), razlika **%.2f KM**."
                              % (_lo[0], _lo[3], _hi[0], _hi[3], _hi[3] - _lo[3]))
        return {"ok": True, "say": "\n".join(_lines), "steps": 1, "engine": "db",
                "fastpath": "compare_prices",
                "evidence_sources": [{"tool": "sql", "sku": x[0]} for x in _rows]}
    except Exception:
        return None

