"""Extracted from gama_harness (gama_fast_analytics); live harness context resolved at call time."""


def fast_analytics(harness, text):
    """SQL_ANALYTICS_FP_V1 (X6/X2): deterministicki top-N/promet/zalihe/ulaz (verificirani recepti).
    Ne delegira motoru (koji odbija analitiku) — sam izvrsi jedan SQL i formatira tabelu."""
    h = harness
    _INT_DB_R32_RE = h._INT_DB_R32_RE
    _fastcheck = h._fastcheck
    _fastpath_off = h._fastpath_off
    _label_for = h._label_for
    _re = h._re
    _requested_json_keys = h._requested_json_keys
    _sql_fp_allowed = h._sql_fp_allowed
    _sql_rows = h._sql_rows
    _typo_fix = h._typo_fix
    _wants_json = h._wants_json
    json = h.json
    log = h.log
    if _fastpath_off():
        return None
    if not _sql_fp_allowed(text):
        return None
    # CODE_INTENT_GUARD_V1 (C11 2026-10-10): request for CODE (write/make me a script/function/program/
    # imenice koda; ne dira ciste analiticke upite tipa 'top 5 kupaca po prometu'.
    try:
        _tguard = str(text or "")
        _codeverb = _re.search(r"\b(napisi|napiši|napravi|kreiraj|generisi|generiši|daj\s+mi|pisi|piši)\b", _tguard, _re.I)
        _codenoun = _re.search(r"(python|\bskript\w*|\bfunkcij\w*|\bprogram\w*|\balgoritam\w*|\bmodul\w*|\bdef\s+\w+\s*\(|\bclass\s+\w+|\bunittest\b|\bcode\b|\bkod\b)", _tguard, _re.I)
        if _codeverb and _codenoun:
            return None
    except Exception:
        pass
    try:
        t = _fastcheck(_typo_fix(text) or "").lower()
        if not any(k in t for k in ("top ", "promet", "zalih", "na stanju", "ulaz", "nabavk", "najprodavan", "najbolj", "zarad",
                                    "kartic", "nenapla", "nepla", "duguj", "dugov", "po mjesec", "po mesec", "dobavlj",
                                    "prodaj", "kupio", "mjesec")) \
           and not _re.search(r"\btop\s*\d", t) \
           and not _re.search(r"\b(lista|listu|izlistaj|prikazi)\b[^.\n]{0,25}\bartikl", t) \
           and not _re.search(r"\b\d+\s+artikal", t):
            return None

        def tbl(hdr, rows, title):
            say = title + "\n\n| " + " | ".join(hdr) + " |\n|" + "|".join(["---"] * len(hdr)) + "|\n"
            for r in rows:
                say += "| " + " | ".join(str(x) for x in r[:len(hdr)]) + " |\n"
            return say

        # ===== S1 SQL RECEPTI (2026-10-10): R21/R20/R32/R15/R16 =====
        if _re.search(r"po\s+mjesec|po\s+mesec|mjesec\w*\s+prodaj|prodaj\w*\s+po\s+mjesec|trend\s+prodaje|prodaja\s+po\s+mjesecima", t) \
           and not _re.search(r"(kupac|kupc\b|konto|dobavljac)", t):  # R21_PERIOD_V1
            import datetime as _dt3
            _ym = _re.search(r'\b(20\d{2})\b', t)
            _y = _ym.group(1) if _ym else str(_dt3.date.today().year)
            _y2 = str(int(_y) + 1)
            rows = _sql_rows("SELECT LEFT(CONVERT(varchar,k.datfakt,120),7) mjesec,"
                             "CAST(SUM(s.kol*s.fakcij) AS numeric(18,2)) neto,"
                             "COUNT(DISTINCT k.brkalk) faktura "
                             "FROM kalk k JOIN kustavke s ON s.brkalk=k.brkalk "
                             "WHERE k.datfakt>='%s-01-01' AND k.datfakt<'%s-01-01' "
                             "GROUP BY LEFT(CONVERT(varchar,k.datfakt,120),7) ORDER BY mjesec DESC" % (_y, _y2))
            if rows:
                if _wants_json(text):
                    return {"ok": True, "fastpath": "analytics", "engine": "db",
                            "say": json.dumps([{"mjesec": r[0], "neto": r[1], "faktura": r[2]} for r in rows],
                                              ensure_ascii=False, indent=2), "steps": 1}
                return {"ok": True, "say": tbl(["mjesec", "neto KM", "faktura"], rows,
                                               "**Prodaja po mjesecima (%s):**" % _y),
                        "steps": 1, "fastpath": "analytics", "engine": "db"}
            return {"ok": True, "say": "**Sales by month (%s):** no invoices recorded in that year." % _y,
                    "steps": 1, "fastpath": "analytics", "engine": "db"}
        if _re.search(r"nenapla[cć]|nepla[cć]|duguj|dugov|potra[zž]ivanj|nije\s+pla", t):
            rows = _sql_rows("SELECT TOP 20 RTRIM(k.konto) konto, REPLACE(RTRIM(kd.naziv),CHAR(13),'') kupac,"
                             "COUNT(DISTINCT k.brkalk) faktura,"
                             "CAST(SUM(s.kol*s.fakcij)*1.17 AS numeric(18,2)) bruto "
                             "FROM kalk k JOIN kustavke s ON s.brkalk=k.brkalk "
                             "LEFT JOIN customers kd ON RTRIM(kd.konto)=RTRIM(k.konto) "
                             "WHERE k.plac=0 GROUP BY k.konto,kd.naziv ORDER BY SUM(s.kol*s.fakcij) DESC")
            if rows:
                if _wants_json(text):
                    return {"ok": True, "fastpath": "analytics", "engine": "db",
                            "say": json.dumps([{"konto": r[0], "kupac": r[1], "faktura": r[2], "bruto": r[3]} for r in rows],
                                              ensure_ascii=False, indent=2), "steps": 1}
                return {"ok": True, "say": tbl(["konto", "kupac", "faktura", "bruto KM (approx)"], rows,
                                               "**Nenaplaćene fakture po kupcu (kalk.plac=0, APPROX):**"
                                               "\n\n> ⚠️ `plac` se ne održava pouzdano — koristi kao orijentir."),
                        "steps": 1, "fastpath": "analytics", "engine": "db"}
        if (_re.search(r"nabavk\w*\s+po\s+dobavlj|po\s+dobavljac|od\s+dobavljac|koliko\s+smo\s+kupili", t) or (_re.search(r"dobavlj", t) and _INT_DB_R32_RE.search(t))):
            _sup = _re.search(r"(?:od|kod)\s+(?!dobavljac)([A-Za-zČĆŽŠĐčćžšđ][\w\.\-]{2,}(?:\s+[A-Za-zČĆŽŠĐčćžšđ][\w\.\-]{2,})?)", text or "")  # R32_SUPPLIER_V2
            _supw = (_sup.group(1).strip() if _sup else "")
            _supf = ("AND RTRIM(d.naziv) LIKE '%%%s%%' " % _supw.replace("'", "''")) if _supw else ""  # R32_SUPPLIER_V1
            rows = _sql_rows("SELECT TOP 15 RTRIM(k.konto) konto, REPLACE(RTRIM(d.naziv),CHAR(13),'') dobavljac,"
                             "COUNT(*) ulaza, CAST(SUM(k.fakvr) AS numeric(18,2)) neto,"
                             "CAST(SUM(k.ipdv) AS numeric(18,2)) pdv "
                             "FROM vkalk k LEFT JOIN customers d ON RTRIM(d.konto)=RTRIM(k.konto) "
                             "WHERE ISNULL(k.pocstanje,0)=0 " + _supf + "GROUP BY k.konto,d.naziv ORDER BY SUM(k.fakvr) DESC")
            if rows:
                if _wants_json(text):
                    return {"ok": True, "fastpath": "analytics", "engine": "db",
                            "say": json.dumps([{"konto": r[0], "dobavljac": r[1], "ulaza": r[2], "neto": r[3], "pdv": r[4]} for r in rows],
                                              ensure_ascii=False, indent=2), "steps": 1}
                return {"ok": True, "say": tbl(["konto", "dobavljac", "ulaza", "neto KM", "pdv KM"], rows,
                                               "**Nabavka po dobavljaču (bez početnog stanja):**"),
                        "steps": 1, "fastpath": "analytics", "engine": "db"}
        if _re.search(r"kartic\w*\s+(?:art|robe|kretanj)|kretanj\w*\s+artikl|ulaz\s+i\s+izlaz|tok\s+artikl", t):
            _toks = _re.findall(r"[A-Za-z0-9\-]{2,14}", text or "")
            _term = None
            for _tw in _toks:
                if _re.search(r"\d", _tw) and _re.search(r"[A-Za-z]", _tw):
                    _term = _tw; break
            if _term is None:
                for _tw in _toks:
                    if _tw.isdigit() and len(_tw) >= 4 and not _re.match(r"^(19|20)\d\d$", _tw):
                        _term = _tw; break
            if _term:
                _code = _term.upper().replace("'", "")
                rows = _sql_rows("SELECT TOP 200 * FROM ("
                                 "SELECT 'ULAZ' tip, CONVERT(varchar,k.datum,120) datum, v.kol, v.fakcij cijena "
                                 "FROM vkalk k JOIN vstavke v ON v.brkalk=k.brkalk WHERE RTRIM(v.sifmat)='%s' "
                                 "UNION ALL SELECT 'IZLAZ', CONVERT(varchar,k.datfakt,120), s.kol, s.fakcij "
                                 "FROM kalk k JOIN kustavke s ON s.brkalk=k.brkalk WHERE RTRIM(s.sifmat)='%s'"
                                 ") t ORDER BY datum DESC" % (_code, _code))  # KARTICA_TOP200_V1
                if rows:
                    _hd = _sql_rows("SELECT RTRIM(m.nazivmat) naziv, RTRIM(m.jm) jm, m.vpc, m.mpc, "
                                    "ISNULL((SELECT SUM(z.kol) FROM zal z WHERE RTRIM(z.sifmat)=RTRIM(m.sifmat)),0) stanje "
                                    "FROM mat m WHERE RTRIM(m.sifmat)='%s'" % _code)
                    _h = ""
                    if _hd:
                        _hz = _hd[0]
                        _h = ("**%s** (%s) — JM: %s | VPC: %s | MPC: %s | stanje: %s\n\n"
                              % (_hz[0], _code, _hz[1], _hz[2], _hz[3], _hz[4]))
                    return {"ok": True, "say": _h + tbl(["tip", "datum", "kol", "cijena"], rows,
                                                   "**Kartica artikla %s (ulaz + izlaz):**" % _code),
                            "steps": 1, "fastpath": "analytics", "engine": "db", "kartica": _code}
        # TOP kupci (R18)
        if _re.search(r"top\s*\d*\s*kup\w*|najbolj\w*\s+kup\w*|najve[cć]\w*\s+kup\w*|kup\w*\s+po\s+prometu", t):
            _m = _re.search(r"top\s+(\d+)", t); n = int(_m.group(1)) if _m else 5
            n = max(1, min(n, 50))  # TOPN_CLAMP_V1
            import datetime as _dtr
            _yrx = _re.search(r'\b(20\d{2})\b', t)
            _y18 = _yrx.group(1) if _yrx else str(_dtr.date.today().year)
            rows = _sql_rows("SELECT TOP %d RTRIM(k.konto) konto,RTRIM(kd.naziv) kupac,"
                             "CAST(SUM(s.kol*s.fakcij) AS numeric(18,2)) neto "
                             "FROM kalk k JOIN kustavke s ON s.brkalk=k.brkalk "
                             "LEFT JOIN customers kd ON RTRIM(kd.konto)=RTRIM(k.konto) "
                             "WHERE k.datfakt>='%s-01-01' AND k.datfakt<'%d-01-01' "
                             "GROUP BY k.konto,kd.naziv ORDER BY SUM(s.kol*s.fakcij) DESC" % (n, _y18, int(_y18)+1))
            if rows:
                if _wants_json(text):
                    _rk = _requested_json_keys(text)  # ANALYTICS_JSON_KEYS_V1
                    if _rk:
                        _act = [(k, _label_for(k, text)) for k in _rk
                                if k in ("konto", "kupac", "neto", "rang")]
                        _lst = []
                        for i, r in enumerate(rows, 1):
                            _d = {}
                            for _col, _lbl in _act:
                                if _col == "rang":
                                    _d[_lbl] = i
                                elif _col == "konto":
                                    _d[_lbl] = r[0]
                                elif _col == "kupac":
                                    _d[_lbl] = r[1]
                                elif _col == "neto":
                                    try:
                                        _d[_lbl] = float(r[2])
                                    except Exception:
                                        _d[_lbl] = r[2]
                            _lst.append(_d)
                        return {"ok": True, "fastpath": "analytics", "engine": "db",
                                "say": json.dumps(_lst, ensure_ascii=False, indent=2), "steps": 1}
                    return {"ok": True, "fastpath": "analytics", "engine": "db",
                            "say": json.dumps([{"rang": i, "konto": r[0], "kupac": r[1], "neto": r[2]}
                                               for i, r in enumerate(rows, 1)], ensure_ascii=False, indent=2),
                            "steps": 1}
                return {"ok": True, "say": tbl(["#", "konto", "kupac", "neto KM"],
                                               [(i, r[0], r[1], r[2]) for i, r in enumerate(rows, 1)],
                                               "**Top %d kupaca po prometu (cijela 2026):**" % n),
                        "steps": 1, "fastpath": "analytics", "engine": "db"}
        if "top" not in t and _re.search(r"(?:prodaj\w*|promet|kupio|kupov)\w*\s+.{0,12}kupc|kupc\w*\s+.{0,12}prodaj", t):
            _mc = _re.search(r"kupc[au]?\s+([A-Za-z0-9\u017d\u0106\u010c\u0160\u0110\u017e\u0107\u010d\u0161\u0111\.\- ]{2,40})", text or "", _re.I)
            _words = []
            if _mc:
                for w in _re.split(r"\s+", _mc.group(1).strip()):
                    w = w.strip(".,;:!?")
                    if len(w) >= 2 and not w.isdigit() and _fastcheck(w).lower() not in (
                            "prodaju", "prodaja", "prodao", "kupio", "kupac", "kupca", "promet", "fakturu",
                            "fakture", "je", "u", "za", "od", "sto", "sta", "sve", "kupovao"):
                        _words.append(w)
            _words = _words[:3]
            if _words:
                _cond = " AND ".join("naziv LIKE '%%%s%%'" % w.replace("'", "") for w in _words)
                rows = _sql_rows("SELECT TOP 25 CONVERT(varchar,k.datfakt,120) datum, RTRIM(k.brkalk) faktura,"
                                 "RTRIM(s.sifmat) sifra, RTRIM(m.nazivmat) naziv, s.kol, s.fakcij "
                                 "FROM kalk k JOIN kustavke s ON s.brkalk=k.brkalk "
                                 "LEFT JOIN mat m ON RTRIM(m.sifmat)=RTRIM(s.sifmat) "
                                 "WHERE k.konto=(SELECT TOP 1 konto FROM customers WHERE %s) "
                                 "ORDER BY k.datfakt DESC" % _cond)
                if rows:
                    return {"ok": True, "say": tbl(["datum", "faktura", "sifra", "naziv", "kol", "fakcij"], rows,
                                                   "**Prodaja kupca '%s':**" % " ".join(_words)),
                            "steps": 1, "fastpath": "analytics", "engine": "db"}
        # TOP artikli (R19)
        if _re.search(r"top\s*\d*\s*artik|najprodavanij|najbolj\w*\s+artik", t):
            _m = _re.search(r"top\s+(\d+)", t); n = int(_m.group(1)) if _m else 10
            n = max(1, min(n, 50))  # TOPN_CLAMP_V1
            import datetime as _dtr2
            _yrx2 = _re.search(r'\b(20\d{2})\b', t)
            _y19 = _yrx2.group(1) if _yrx2 else str(_dtr2.date.today().year)
            rows = _sql_rows("SELECT TOP %d RTRIM(s.sifmat) sifra,RTRIM(m.nazivmat) naziv,SUM(s.kol) kol,"
                             "CAST(SUM(s.kol*s.fakcij) AS numeric(18,2)) neto "
                             "FROM kalk k JOIN kustavke s ON s.brkalk=k.brkalk "
                             "LEFT JOIN mat m ON RTRIM(m.sifmat)=RTRIM(s.sifmat) "
                             "WHERE k.datfakt>='%s-01-01' AND k.datfakt<'%d-01-01' "
                             "GROUP BY s.sifmat,m.nazivmat ORDER BY SUM(s.kol*s.fakcij) DESC" % (n, _y19, int(_y19)+1))
            if rows:
                if _wants_json(text):
                    _kws = _re.findall(r'(šifra|sifra|naziv|količina|kolicina|kol|promet|neto|cijena|rang)', (text or "").lower())
                    _cols = []
                    for _k in _kws:
                        _c = {"šifra": "sifra", "količina": "kol", "kolicina": "kol", "promet": "neto", "cijena": "neto"}.get(_k, _k)
                        if _c in ("sifra", "naziv", "kol", "neto", "rang") and _c not in _cols:
                            _cols.append(_c)
                    if len(_cols) >= 2:
                        _o = []
                        for i, r in enumerate(rows, 1):
                            _d = {}
                            for _c in _cols:
                                _d[_c] = {"sifra": r[0], "naziv": r[1], "kol": r[2], "neto": r[3], "rang": i}[_c]
                            _o.append(_d)
                        return {"ok": True, "fastpath": "analytics", "engine": "db",
                                "say": json.dumps(_o, ensure_ascii=False, indent=2), "steps": 1}
                    return {"ok": True, "fastpath": "analytics", "engine": "db",
                            "say": json.dumps([{"rang": i, "sifra": r[0], "naziv": r[1], "kol": r[2], "neto": r[3]}
                                               for i, r in enumerate(rows, 1)], ensure_ascii=False, indent=2),
                            "steps": 1}
                return {"ok": True, "say": tbl(["#", "sifra", "naziv", "kol", "neto KM"],
                                               [(i, r[0], r[1], r[2], r[3]) for i, r in enumerate(rows, 1)],
                                               "**Top %d artikala (cijela 2026):**" % n),
                        "steps": 1, "fastpath": "analytics", "engine": "db"}
        _doc_guard = any(k in t for k in ("napravi", "word", "excel", "pdf", "dokument", "tabel", "izvjest",
                                          "fajl", "file", "xlsx", "docx", "csv", "posalji", "mail", "ponud"))
        if not _doc_guard and (_re.search(r"\b(lista|listu|izlistaj|prikazi)\b[^.\n]{0,25}\bartikl", t) or _re.search(r"\b\d+\s+artikal", t)):
            _m = _re.search(r"(\d+)\s*artikal", t)
            n = int(_m.group(1)) if _m else 10
            n = max(1, min(n, 100))
            rows = _sql_rows("SELECT TOP %d LTRIM(RTRIM(m.sifmat)) sifra,LTRIM(RTRIM(m.nazivmat)) naziv,m.vpc,m.mpc,LTRIM(RTRIM(m.jm)) jm,"
                             "ISNULL((SELECT SUM(z.kol) FROM zal z WHERE RTRIM(z.sifmat)=RTRIM(m.sifmat)),0) stanje "
                             "FROM mat m WHERE LTRIM(RTRIM(m.sifmat))<>'' AND LTRIM(RTRIM(m.nazivmat))<>'' ORDER BY m.sifmat" % n)
            if rows:
                if _wants_json(text):
                    return {"ok": True, "fastpath": "analytics", "engine": "db",
                            "say": json.dumps([{"sifra": r[0], "naziv": r[1], "vpc": r[2], "mpc": r[3],
                                                "jm": r[4], "stanje": r[5]} for r in rows],
                                              ensure_ascii=False, indent=2), "steps": 1}
                return {"ok": True, "say": tbl(["sifra", "naziv", "vpc", "mpc", "jm", "stanje"], rows,
                                               "**Lista %d artikala:**" % n),
                        "steps": 1, "fastpath": "analytics", "engine": "db"}
        # PROMET (R17/R21)
        if "promet" in t:
            # PROMET_PERIOD_V1 (S20): compute the REAL period (was hardcoded 2026-10-01 = MTD, the label lied).
            import datetime as _dt2
            _yr = _re.search(r'\b(20\d{2})\b', t)
            _per_end = None  # PROMET_UPPER_BOUND_V1: without an upper bound '>=2019-01-01' also catches 2026
            if _yr:
                _per = _yr.group(1) + "-01-01"; _lbl = "cijela " + _yr.group(1)
                _per_end = str(int(_yr.group(1)) + 1) + "-01-01"
            elif ("30 dan" in t or "zadnj" in t):
                _per = (_dt2.date.today() - _dt2.timedelta(days=30)).isoformat()
                _lbl = "zadnjih 30 dana (od %s)" % _per
            elif "mjesec" in t or "mjeseca" in t:
                _per = _dt2.date.today().replace(day=1).isoformat()
                _lbl = "ovaj mjesec (od %s)" % _per
            elif "godin" in t:
                _per = _dt2.date.today().replace(month=1, day=1).isoformat()
                _lbl = "ova godina (od %s)" % _per
                _per_end = str(_dt2.date.today().year + 1) + "-01-01"
            else:
                _per = _dt2.date.today().replace(month=1, day=1).isoformat(); _lbl = "ova godina (od %s)" % _per
                _per_end = str(_dt2.date.today().year + 1) + "-01-01"
            rows = _sql_rows("SELECT CAST(SUM(s.kol*s.fakcij) AS numeric(18,2)) neto,"
                             "CAST(SUM(s.kol*s.fakcij)*1.17 AS numeric(18,2)) bruto,COUNT(DISTINCT k.brkalk) faktura "
                             "FROM kalk k JOIN kustavke s ON s.brkalk=k.brkalk WHERE k.datfakt>='%s'%s"
                             % (_per, (" AND k.datfakt<'%s'" % _per_end) if _per_end else ""))
            if not rows or not rows[0] or rows[0][0] is None:
                return {"ok": True, "say": "**Revenue (%s):** no invoices recorded in that period." % _lbl,
                        "steps": 1, "fastpath": "analytics", "engine": "db"}
            if rows and rows[0]:
                r = rows[0]
                return {"ok": True, "say": "**Promet (%s):** neto **%s KM**, bruto (sa PDV) **%s KM**, faktura: **%s**."
                        % (_lbl, r[0], r[1], r[2]), "steps": 1, "fastpath": "analytics", "engine": "db"}
        _artcode = _re.search(r'\b([A-Z0-9]{4,}[A-Z0-9\-]*)\b', text or "")
        if _artcode and _re.search(r"[A-Z]", _artcode.group(1)) and _re.search(r"zalih|na stanju", t):
            _c1 = _artcode.group(1)
            _r1 = _sql_rows("SELECT RTRIM(z.sifmat) sifra,RTRIM(m.nazivmat) naziv,ISNULL(z.kol,0) kol "
                            "FROM mat m LEFT JOIN zal z ON RTRIM(z.sifmat)=RTRIM(m.sifmat) "
                            "WHERE RTRIM(m.sifmat)='%s'" % _c1.replace("'", "''"))
            if _r1:
                _a1 = _r1[0]
                _has = float(_a1[2] or 0) > 0
                return {"ok": True, "say": "**%s** (%s) — na stanju: **%s**%s" % (
                    _a1[1], _a1[0], _a1[2], "" if _has else "  (nema na stanju)"),
                    "steps": 1, "fastpath": "analytics", "engine": "db"}
            return {"ok": False, "say": "Item '%s' was not found in the catalog." % _c1, "steps": 1}
        if _re.search(r"zalih|na stanju", t) and _re.search(r"<=\s*0|< ?0|manj|nisk|nema|ispod|negativ", t):
            cnt = _sql_rows("SELECT COUNT(*) FROM zal WHERE kol<=0")
            rows = _sql_rows("SELECT TOP 30 RTRIM(z.sifmat) sifra,RTRIM(m.nazivmat) naziv,z.kol "
                             "FROM zal z JOIN mat m ON RTRIM(m.sifmat)=RTRIM(z.sifmat) WHERE z.kol<=0 ORDER BY z.kol")
            n = cnt[0][0] if cnt and cnt[0] else len(rows)
            say = "**Artikala sa zalihom <=0: %s** (prikaz 30)\n\n" % n
            say += tbl(["sifra", "naziv", "kol"], rows, "") if rows else "Nema."
            return {"ok": True, "say": say, "steps": 1, "fastpath": "analytics", "engine": "db"}
        if _re.search(r"ulaz\w*\s+robe|zadnj\w*\s+ulaz|nabavk", t):
            _mn = _re.search(r"(?:zadnj\w*|top)\s+(\d+)", t); n = int(_mn.group(1)) if _mn else 10  # ULAZ_TOPN_V1 (S20)
            _ma = _re.search(r"\b([A-Za-z]{2,}[A-Za-z0-9\-]*[0-9][A-Za-z0-9\-]*)\b", text or ""); _af = ("JOIN vstavke vs ON vs.brkalk=k.brkalk AND RTRIM(vs.sifmat)='%s' " % _ma.group(1).upper().replace("'", "''")) if _ma else ""
            _q12 = ("SELECT TOP %d RTRIM(k.brkalk) brkalk,CONVERT(varchar,k.datum,120) datum,"
                    "RTRIM(k.konto) konto,REPLACE(RTRIM(d.naziv),CHAR(13),'') dobavljac,"
                    "RTRIM(k.brfakture) brfakture,CAST(k.fakvr AS numeric(18,2)) neto,"
                    "CAST(k.ipdv AS numeric(18,2)) pdv "
                    "FROM vkalk k ") % n
            rows = _sql_rows(_q12 + _af + "LEFT JOIN customers d ON RTRIM(d.konto)=RTRIM(k.konto) "
                             "ORDER BY k.idbroj DESC")
            if rows:
                return {"ok": True, "say": tbl(["kalkulacija", "datum", "konto", "dobavljac", "br. fakture", "neto KM", "PDV KM"], rows,
                                               (("**Zadnjih %d ulaza robe za %s (kalkulacije nabavke):**" % (n, _ma.group(1).upper())) if _ma else ("**Zadnjih %d ulaza robe (kalkulacije nabavke):**" % n))),
                        "steps": 1, "fastpath": "analytics", "engine": "db"}
    except Exception as e:
        log("try_fast_analytics greska: %s" % str(e)[:140])
        return None
    return None


