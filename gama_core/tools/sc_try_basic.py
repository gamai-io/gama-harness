"""Extracted from gama_harness (gama_sc_try_basic); live harness context resolved at call time."""


def sc_try_basic(harness, raw):
    """Determinism: 'X percent of Y', VAT with/without, EUR<->KM (fixed 1.95583), today's date."""
    h = harness
    _agent_first = h._agent_first
    _is_code_task = h._is_code_task
    _re = h._re
    _sc_numeric_ok = h._sc_numeric_ok
    try:
        if _is_code_task(raw) or (_agent_first() and not _sc_numeric_ok(raw)):
            return None
        t = str(raw or "").strip().lower().replace("\n", " ")
        if not t or len(t) > 200:
            return None
        # siguran za regex deterministiku -> model.
        if _re.search(r"(?:^|[^\d])-\s*\d", t):
            return None
        if (_re.search(r"(?i)\b(koji je|koja je|koje je|gdje je|gde je|kako se zove|ko je|\u0161ta je|sta je|"
                       r"what is|who is|where is)\b", t) and _re.search(r"(?i)\b(i|te|a)\b", t)):
            return None
        from decimal import Decimal as _D, ROUND_HALF_UP as _RH
        def _d(x):
            return _D(str(x).replace(",", "."))
        def _f(x):
            return str(_D(x).quantize(_D("0.01"), rounding=_RH))

        m = _re.search(r"(\d+(?:[.,]\d+)?)\s*(?:%|posto|procenata)\s*(?:od)\s*(\d+(?:[.,]\d+)?)", t)
        if m:
            v = _d(m.group(1)) * _d(m.group(2)) / _D(100)
            _tot = _d(m.group(2)) + v
            return {"ok": True, "say": "%s%% od %s = **%s** (ukupno: **%s**)" % (
                m.group(1), m.group(2), _f(v), _f(_tot)), "shortcircuit": "pct"}

        # 2) VAT (BiH 17%) — "bez pdv" => amount / 1.17, "sa pdv" => *1.17, "pdv na X" => *0.17
        # PDV_BASE_FIX_V1 (2026-11-21): the base is the AMOUNT, never the percentage ("17% PDV na 250 KM" -> 250).
        if "pdv" in t:
            _rate = _D("17")
            _rm = _re.search(r"(\d+(?:[.,]\d+)?)\s*%\s*pdv|pdv\w*\s*(?:od\s*)?(\d+(?:[.,]\d+)?)\s*%", t)
            if _rm:
                _rate = _d(_rm.group(1) or _rm.group(2))
            _pct_vals = set(m.group(1) for m in _re.finditer(r"(\d+(?:[.,]\d+)?)\s*%", t))
            _cands = []
            for _mm in _re.finditer(r"\d+(?:[.,]\d+)?", t):
                _v = _mm.group(0)
                if _v in _pct_vals or t[_mm.end():].lstrip().startswith("%"):
                    continue
                _cands.append(_d(_v))
            if len(set(_cands)) == 1:
                x = _cands[0]
                if _re.search(r"\bbez\s+pdv|iznos\s+bez|osnovic", t):
                    return {"ok": True, "say": "%s bez PDV (%s%%) = **%s**" % (_f(x), _rate, _f(x / (1 + _rate / _D(100)))),
                            "shortcircuit": "pdv_bez"}
                if _re.search(r"\bsa\s+pdv|s\s+pdv|ukupno\s+s\s+pdv|\+\s*pdv|plus\s+pdv", t):
                    return {"ok": True, "say": "%s + PDV %s%% = **%s**" % (_f(x), _rate, _f(x * (1 + _rate / _D(100)))),
                            "shortcircuit": "pdv_sa"}
                _pdv = x * _rate / _D(100)
                return {"ok": True, "say": "PDV %s%% na %s = **%s** (ukupno %s)" % (_rate, _f(x), _f(_pdv), _f(x + _pdv)),
                        "shortcircuit": "pdv_iznos"}
            return None

        # 3) EUR <-> KM (fiksni kurs 1 EUR = 1.95583 BAM)
        m = _re.search(r"(\d+(?:[.,]\d+)?)\s*(eur|eura|euro|€)\s*(?:u|na|->|=>)\s*(km|bam|maraka|marak)", t)
        if m:
            v = _d(m.group(1)) * _D("1.95583")
            return {"ok": True, "say": "%s EUR = **%s KM** (kurs 1 EUR = 1,95583 KM)" % (_f(_d(m.group(1))), _f(v)),
                    "shortcircuit": "eur_km"}
        m = _re.search(r"(\d+(?:[.,]\d+)?)\s*(km|bam|maraka|marak)\s*(?:u|na|->|=>)\s*(eur|eura|euro|€)", t)
        if m:
            v = _d(m.group(1)) / _D("1.95583")
            return {"ok": True, "say": "%s KM = **%s EUR** (kurs 1 EUR = 1,95583 KM)" % (_f(_d(m.group(1))), _f(v)),
                    "shortcircuit": "km_eur"}

        if _re.search(r"(?i)\b(sutra|juce|ju\u010de|prekosutra)\b", t):
            return None
        if _re.fullmatch(r"(?:koji\s+je\s+)?(?:danas\s+)?(?:datum|dan|dan\s+danas)[?!.]*", t) or \
           _re.fullmatch(r"koji\s+je\s+danas\s+(?:dan|datum)[?!.]*", t):
            import datetime as _dt
            _dns = ("ponedjeljak", "utorak", "srijeda", "četvrtak", "petak", "subota", "nedjelja")
            n = _dt.datetime.now()
            return {"ok": True, "say": "Danas je **%s, %02d.%02d.%d**." % (_dns[n.weekday()], n.day, n.month, n.year),
                    "shortcircuit": "date"}
    except Exception:
        return None
    return None


