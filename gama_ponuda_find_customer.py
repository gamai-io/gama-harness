"""Extracted from gama_harness (gama_ponuda_find_customer); live harness context resolved at call time."""


def ponuda_find_customer(harness, raw):
    """PONUDA_CUSTOMER_V1: customer exclusively from SQL customers (COLLATE Latin1_General_CI_AI); no fallback."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _PONUDA_BRAND_TOK = h._PONUDA_BRAND_TOK
    _PONUDA_STOP = h._PONUDA_STOP
    _folda = h._folda
    _last_cust_get = h._last_cust_get
    _last_cust_set = h._last_cust_set
    _ponuda_customer_phrases = h._ponuda_customer_phrases
    _ponuda_sql = h._ponuda_sql
    _re = h._re
    try:
        if _re.search(r"\bisti\s+kupac\b|\bistog\s+kupca\b|\bprethodn\w*\s+kupac\b",
                      str(raw or ""), _re.I):
            _sid0 = None
            try:
                _sid0 = _CUR_SID_V.get()
            except Exception:
                _sid0 = None
            _lc = _last_cust_get(_sid0)
            if _lc:
                _out = dict(_lc)
                _out["ok"] = True
                return _out
    except Exception:
        pass
    try:
        for _k in _re.findall(r"\b(\d{5,6})\b", str(raw or ""))[:4]:
            for _row in _ponuda_sql("SELECT TOP 1 LTRIM(RTRIM(konto)), LTRIM(RTRIM(naziv)), "
                                    "LTRIM(RTRIM(ISNULL(ADRESA,''))), LTRIM(RTRIM(ISNULL(mjesto,''))), "
                                    "LTRIM(RTRIM(ISNULL(matbroj,''))), LTRIM(RTRIM(ISNULL(telefon,''))), "
                                    "ISNULL(nosyspdv,0) FROM customers WHERE LTRIM(RTRIM(konto)) = '%s'" % _k):
                _r = _row
                if len(_r) >= 6:
                    return {"ok": True, "konto": _r[0], "naziv": _r[1], "adresa": _r[2],
                            "mjesto": _r[3], "matbroj": _r[4], "telefon": _r[5], "nosyspdv": _r[6]}
    except Exception:
        pass
    cands = _ponuda_customer_phrases(raw)
    if not cands:
        return {"ok": False, "err": "customer not found"}
    scored = []
    # FIXCUST_V1: primarni token = prva rijec PRVOG kandidata (npr. ACME iz "ACME Graco 795").
    _ptoks = _re.findall(r"[A-Za-z\u00c0-\u017e]{2,}", cands[0] or "")
    _primary = _folda(_ptoks[0].lower()) if _ptoks else ""
    for c in cands[:6]:
        esc = c.replace("'", "''")
        q = ("SELECT TOP 10 LTRIM(RTRIM(konto)), LTRIM(RTRIM(naziv)), "
             "LTRIM(RTRIM(ISNULL(ADRESA,''))), LTRIM(RTRIM(ISNULL(mjesto,''))), "
             "LTRIM(RTRIM(ISNULL(matbroj,''))), LTRIM(RTRIM(ISNULL(telefon,''))), ISNULL(nosyspdv,0) "
             "FROM customers WHERE naziv COLLATE Latin1_General_CI_AI LIKE '%" + esc + "%' "
             "OR LTRIM(RTRIM(konto)) COLLATE Latin1_General_CI_AI = '" + esc + "'")
        toks = [x for x in _re.findall(r"[A-Za-z\u00c0-\u017e]{2,}", c)
                if _folda(x.lower()) not in _PONUDA_STOP and not _PONUDA_BRAND_TOK.match(x)]
        for row in _ponuda_sql(q):
            konto, naziv = row[0], row[1]
            nf = _folda(naziv.lower())
            sc = (sum(1 for x in toks if _folda(x.lower()) in nf) / float(len(toks))) if toks else 0.0
            if toks and nf.startswith(_folda(toks[0].lower())):
                sc += 0.5
            if _primary and nf.startswith(_primary):
                sc += 1.0  # FIXCUST_V1: prvi token odlucuje (ACME > GRACOTECH)
            scored.append((sc, konto, naziv, row))
    if not scored:
        return {"ok": False, "err": "customer not found"}
    scored.sort(key=lambda x: -x[0])
    top = scored[0][0]
    if top <= 0:
        return {"ok": False, "err": "customer not found"}
    uniq = {}
    for x in scored:
        if abs(x[0] - top) < 1e-9:
            uniq[x[1]] = x
    if len(uniq) > 1:
        names = ", ".join("%s (%s)" % (x[2], x[1]) for x in list(uniq.values())[:4])
        return {"ok": False, "err": "customer is ambiguous:" + names}
    x = list(uniq.values())[0]
    row = x[3]
    _res_c = {"ok": True, "konto": x[1], "naziv": x[2], "adresa": row[2], "mjesto": row[3],
              "matbroj": row[4], "telefon": row[5],
              "nosyspdv": 1 if str(row[6]).strip().lower() in ("1", "true", "da", "y") else 0}
    try:
        _sid1 = None
        try:
            _sid1 = _CUR_SID_V.get()
        except Exception:
            _sid1 = None
        _last_cust_set(_sid1, _res_c)
    except Exception:
        pass
    return _res_c


