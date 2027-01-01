"""Extracted from gama_harness (try_fast_date_diff) into gama_core.fastpath.try_fast_date_diff; live harness context resolved at call time."""


def try_fast_date_diff(harness, text):
    """DATE_DIFF_FP_V1: 'od 25.02.2027 do 01.03.2027' / 'rok 25.02.2027 ... do 01.03.2027'."""
    h = harness
    try:
        import re as _rr
        from datetime import date as _dt
        t = str(text or "")
        if not _rr.search(r"(?i)(koliko\s+dana|dana\s+do|razlik\w*\s+datuma|do\s+\d{1,2}[./]\d{1,2}[./]\d{4})", t):
            return None
        _ds = _rr.findall(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4})\b", t)
        if len(_ds) < 2:
            return None
        def _d(x):
            return _dt(int(x[2]), int(x[1]), int(x[0]))
        a, b = _d(_ds[0]), _d(_ds[1])
        if b < a:
            a, b = b, a
        n = (b - a).days
        _sa = "%02d.%02d.%d" % (int(_ds[0][0]), int(_ds[0][1]), int(_ds[0][2]))
        _sb = "%02d.%02d.%d" % (int(_ds[1][0]), int(_ds[1][1]), int(_ds[1][2]))
        return {"ok": True, "engine": "fast-date", "fastpath": "date_diff", "steps": 1,
                "say": ("Od **%s** do **%s** ima **%d dana** (razlika datuma; početni dan se ne računa)."
                        % (_sa, _sb, n)),
                "trajectory": [{"tool": "date_diff", "ok": True, "args": {"od": _sa, "do": _sb}}]}
    except Exception:
        return None

