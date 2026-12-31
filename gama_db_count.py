"""Extracted from gama_harness (gama_db_count); live harness context resolved at call time."""


def db_count(harness, text):
    """DBCOUNT_V1: deterministicki COUNT za poznate tabele (tacno + brzo)."""
    h = harness
    _DB_COUNT_CACHE = h._DB_COUNT_CACHE
    _folda = h._folda
    _re = h._re
    _sql_fp_allowed = h._sql_fp_allowed
    _strip_json_req = h._strip_json_req
    _wants_json = h._wants_json
    json = h.json
    mcp_call = h.mcp_call
    os = h.os
    time = h.time
    _raw = str(text or "")
    if not _sql_fp_allowed(_raw):
        return None
    _wj = _wants_json(_raw)
    _txt = _strip_json_req(_raw)                # JSON_STRIP_V1: "u JSON" ne smije obarati match
    t=_folda(_txt.lower())
    if "koliko" not in t and "broj" not in t and "ima li" not in t:
        return None
    if _re.search(r'(nadji|nađi|konto|matbroj|maticni|maticni\s+broj|za\s+[A-Z]|[A-Z]{3,})', _txt):
        return None
    if _re.search(r'(koliko|broj)[^?]{0,40}(kupac|artika|faktur|ra[cč]un|dobavljac)[^?]{0,60}\b(u|za|iz|od|sa)\s+(?!bazi)\w', t) \
       or _re.search(r'(zadnj\w*\s+\d+|ovaj\s+mjesec|prosli\s+mjesec|ove\s+godine|marke|brenda|\bmarka\b|sifra|šifra|salon|prodavnic)', t):
        return None
    if _re.search(r'(zalih|lager|na\s+stanju|manj|nulu|nula|<=|<|>|ve[cć]|iznad|ispod)', t):
        return None
    if _re.search(r'(promet|ukupn|prosjec|prosjek|najbolj|mjesec|trend|analiz|izdvoji|sažmi|sazmi|priorit)', t):
        return None
    if not _re.search(r'(koliko\s+(ima\s+|imamo\s+|imaju\s+|je\s+)?(kupac|artika|faktur|ra[cč]un|dobavljac|dokumenat)|broj\s+(kupac|artika|faktur|ra[cč]un|dobavljac|dokumenat)|koliko\s+kupaca\s+u\s+bazi)', t):
        return None
    m=None
    if _re.search(r'\bkupc|\bkupac', t): m=("customers","kupaca")
    elif _re.search(r'\bartik|\bproizvod', t): m=("mat","artikala")
    elif _re.search(r'\bfaktur|\bracun|\bdokumen', t): m=("kalk","faktura")  # DBCOUNT_FAKTURE_V1 (S3)
    elif _re.search(r'\bdobavljac', t): m=("customers","dobavljaca")
    if not m:
        return None
    def _out(n, cached=False):
        try:
            if isinstance(n, str) and n.strip().lstrip("-").isdigit():
                n = int(n.strip())
            elif isinstance(n, float) and n.is_integer():
                n = int(n)
        except Exception:
            pass
        if _wj:
            say = json.dumps({"broj_%s" % m[1]: n, "tabela": m[0]}, ensure_ascii=False, indent=2)
        else:
            say = "Ukupno **%s %s** u bazi." % (n, m[1])
        d = {"ok": True, "say": say, "engine": "db", "fastpath": "dbcount", "verified": True,
             "trajectory": [{"tool": "sql", "ok": True,
                             "args": {"query": ("SELECT COUNT(*) FROM %s" % m[0]) +
                                      (" WHERE RTRIM(konto) LIKE '4%'" if m[1] == "dobavljaca" else ""),
                                      "db": "appdb"}}]}
        if cached:
            d["cached"] = True
        return d
    try:
        _ck = "appdb|%s|global" % m[0]
        try:
            _cttl = float(os.environ.get("GAMA_DBCOUNT_TTL", "45"))
        except Exception:
            _cttl = 45.0
        _cc = _DB_COUNT_CACHE.get(_ck)
        if _cc and (time.time() - _cc[0]) < _cttl:
            return _out(_cc[1], True)
        _cntq = "SELECT COUNT(*) AS n FROM %s" % m[0]
        if m[1] == "dobavljaca":
            _cntq += " WHERE RTRIM(konto) LIKE '4%'"
        r=mcp_call("sql",{"query":_cntq,"db":"appdb"})
        rows=((r.get("result") or {}) if isinstance(r.get("result"),dict) else {}).get("rows") or r.get("rows") or []
        if rows and rows[0]:
            n=rows[0][0]
            _DB_COUNT_CACHE[_ck]=(time.time(), n)
            return _out(n)
    except Exception:
        pass
    return None


