"""Extracted from gama_harness (gama_try_fast_csv_report); live harness context resolved at call time."""


def try_fast_csv_report(harness, text):
    """GENERAL_FILE_FAST_V1 (2026-10-22): deterministic CSV -> exactly 3 lines of report.md.
    Only a clear pattern (csv input + report.md output + amount/paid/rows) — otherwise None."""
    h = harness
    _fastpath_off = h._fastpath_off
    _re = h._re
    os = h.os
    time = h.time
    if _fastpath_off():
        return None
    t = str(text or "")
    if len(t) > 800:
        return None
    tl = t.lower()
    if ".csv" not in tl or "report" not in tl:
        return None
    if not ("amount" in tl and "paid" in tl and ("rows" in tl or "redova" in tl)):
        return None
    _csvs = _re.findall(r'(/[^\s,;`"\']+\.csv)', t)
    _outs = _re.findall(r'(/[^\s,;`"\']+\.(?:md|txt))', t)
    if not _csvs or not _outs:
        return None
    _cp, _op = _csvs[0], _outs[0]
    if not os.path.isfile(_cp):
        return None
    try:
        from decimal import Decimal, ROUND_HALF_UP
        import csv as _csv
        _t0 = time.time()
        with open(_cp, "r", encoding="utf-8-sig", newline="") as _f:
            _rdr = _csv.DictReader(_f)
            _rows = list(_rdr or [])
        _keys = {str(k).strip().lower(): k for k in (_rdr.fieldnames or [])}
        _ka = _keys.get("amount")
        _ks = _keys.get("status")
        if not _ka or not _ks:
            return None
        _total = Decimal("0")
        for _r in _rows:
            try:
                _total += Decimal(str(_r.get(_ka) or "0").strip().replace(",", "."))
            except Exception:
                pass
        _total = _total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        _paid = sum(1 for _r in _rows if str(_r.get(_ks) or "").strip().lower() == "paid")
        _content = "rows=%d\ntotal=%s\npaid=%d\n" % (len(_rows), _total, _paid)
        _d = os.path.dirname(_op)
        if _d:
            os.makedirs(_d, exist_ok=True)
        with open(_op, "w", encoding="utf-8") as _f:
            _f.write(_content)
        return {"ok": True, "say": _content.strip(), "steps": 1, "engine": "fast",
                "fastpath": "csv_report", "file": _op,
                "ms": int((time.time() - _t0) * 1000)}
    except Exception:
        return None


