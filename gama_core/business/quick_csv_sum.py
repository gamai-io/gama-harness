"""Extracted from gama_harness (gama_quick_csv_sum); live harness context resolved at call time."""


def quick_csv_sum(harness, text):
    """QUICK_CSV_SUM_V1: deterministic sum/average of a CSV column for BS + EN phrasing."""
    _h = harness
    _lang_of_text = _h._lang_of_text
    _num_parse = _h._num_parse
    _re = _h._re
    os = _h.os
    try:
        t = str(text or "").strip()
        if not (10 <= len(t) <= 300):
            return None
        if not _re.search(r"(?i)(saberi|sumiraj|zbir|suma|ukupno|prosjek|average|\bsum\b|\btotal\b|\baverage\b|\bmean\b)", t):
            return None
        mp = _re.search(r"(/[\w./@+-]+\.(?:csv|tsv))", t)
        if not mp:
            return None
        _fp = mp.group(1)
        if not os.path.isfile(_fp):
            return None
        mc = _re.search(r"(?i)(?:kolon\w*|kolonu|stupac|column|col)\s*[\"'`]?([A-Za-z0-9_ .-]{1,40}?)[\"'`]?\s*(?:\?|$|,|\.|i\b|in\b)", t)
        _col = mc.group(1).strip() if mc else ""
        import csv as _csv
        with open(_fp, newline="", encoding="utf-8", errors="replace") as f:
            rows = list(_csv.reader(f, delimiter=("\t" if _fp.endswith(".tsv") else ",")))
        if len(rows) < 2:
            return None
        hdr = [str(x).strip() for x in rows[0]]
        idx = -1
        if _col:
            for i, h in enumerate(hdr):
                if h.lower() == _col.lower():
                    idx = i
                    break
        if idx < 0:
            best = (-1, 0)
            for i in range(len(hdr)):
                vals = []
                for r in rows[1:]:
                    if i < len(r):
                        _pv0 = _num_parse(r[i])
                        if _pv0 is not None:
                            vals.append(_pv0)
                if len(vals) > best[1]:
                    best = (i, len(vals))
            if best[1] >= max(2, len(rows) // 2):
                idx = best[0]
        if idx < 0:
            return None
        vals = []
        for r in rows[1:]:
            if idx < len(r):
                _pv1 = _num_parse(r[idx])
                if _pv1 is not None:
                    vals.append(_pv1)
        if not vals:
            return None
        _sum = sum(vals)
        _want_avg = bool(_re.search(r"(?i)(prosjek|average|mean)", t))
        _val = (_sum / len(vals)) if _want_avg else _sum
        _en = _lang_of_text(t) == "en"
        _say = ("**%s** of column `%s` in `%s` (n=%d)." % (
            "Average" if _want_avg else "Sum", hdr[idx] if idx < len(hdr) else idx + 1,
            os.path.basename(_fp), len(vals))) if _en else ("**%s** kolone `%s` u `%s` (n=%d)." % (
            "Prosjek" if _want_avg else "Zbir", hdr[idx] if idx < len(hdr) else idx + 1,
            os.path.basename(_fp), len(vals)))
        _num = ("%d" % int(round(_val))) if abs(_val - round(_val)) < 1e-9 else ("%.2f" % _val)
        _say = _num + "\n\n" + _say
        return {"ok": True, "engine": "file_io", "fastpath": "quick_csv_sum", "steps": 1,
                "verified": True, "value": _val, "say": _say,
                "trajectory": [{"tool": "fs_read", "args": {"path": _fp}, "ok": True}]}
    except Exception:
        return None


