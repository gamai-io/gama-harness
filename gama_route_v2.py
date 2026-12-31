"""Extracted from gama_harness (gama_route_v2); live harness context resolved at call time."""


def route_v2(harness, text):
    h = harness
    _artikal_full = h._artikal_full
    _artikal_say = h._artikal_say
    _biz_fp_allowed = h._biz_fp_allowed
    _cur_sid_now = h._cur_sid_now
    _db_from_text = h._db_from_text
    _fastpath_off = h._fastpath_off
    _folda = h._folda
    _local_sql = h._local_sql
    _looks_compound = h._looks_compound
    _ponuda_compare_req = h._ponuda_compare_req
    _ponuda_context_req = h._ponuda_context_req
    _ponuda_drop_req = h._ponuda_drop_req
    _ponuda_has_items_hint = h._ponuda_has_items_hint
    _ponuda_info_req = h._ponuda_info_req
    _ponuda_last_get = h._ponuda_last_get
    _re = h._re
    _single_intent = h._single_intent
    _sql_fp_allowed = h._sql_fp_allowed
    _truncate = h._truncate
    log = h.log
    try_fast_capital_pct = h.try_fast_capital_pct
    try_fast_doc = h.try_fast_doc
    try_fast_freeapi = h.try_fast_freeapi
    try_fast_kontiraj = h.try_fast_kontiraj
    try_fast_qr = h.try_fast_qr
    try_fast_remote = h.try_fast_remote
    try_fast_research = h.try_fast_research
    try_fast_sistem = h.try_fast_sistem
    try_fast_web = h.try_fast_web
    if _fastpath_off():
        return None
    try:
        raw = text if isinstance(text, str) else str(text)
        t = _folda(raw.lower())
    except Exception:
        return None
    try:
        if _looks_compound(raw) or (not _single_intent(raw)):
            log("COMPOUND -> agent loop (bez fastpatha): %s" % _truncate(raw, 80))
            return None
        if _biz_fp_allowed() and (_re.search(r'\b(ponud|predracun)', t) or (_re.search(r'\bipak\b', t) and _ponuda_has_items_hint(raw))) and not _re.search(r'\b(word|docx|excel|xlsx|dokument|tabela|email|mejl|mail|draft|nacrt|napi\u0161i|napisi|prevedi|prevod|translate|translation)\b', t) and (not _ponuda_info_req(raw) or _ponuda_compare_req(raw)):
            if _ponuda_compare_req(raw) or _ponuda_drop_req(raw) or (_ponuda_context_req(raw) and _ponuda_last_get(_cur_sid_now())):
                return None
            if not _ponuda_has_items_hint(t):
                return {"ok": True, "say": "Za ponudu mi trebaju kupac i stavke. Npr: \"ponuda za <kupac>, <sifra> x2\".", "steps": 1, "fastpath": "ponuda-ask"}
        # 2) DOC
        if _re.search(r'\b(word|docx|excel|xlsx|dokument)', t) and _re.search(r'\b(napravi|kreiraj|napisi|generisi)', t) \
           and not _re.search(r'(kup[ac]|ponud|faktur|artik|sql|baz|cijen|zalih|skil|racun)', t):
            r = try_fast_doc(raw)
            if r: return r
        # 2b) KONTIRANJE — deterministicki (PDV 17% BiH)
        if _re.search(r'\b(kontiraj|kontiranje|proknjiz|proknjiž)\w*', t):
            r = try_fast_kontiraj(raw)
            if r: return r
        if _sql_fp_allowed(raw) and _re.search(r'\b(sql|baza|bazu|appdb|appdb2|appdb3|appdb4)\b', t) and _re.search(r'\b(kupac|kupci|korisnik|korisnici|artikl|zalih|cijen|cjen|promet)\b', t) \
           and _re.search(r'\b(koliko|broj|count)\b', t) and any(k in t for k in ("kupac", "kupci", "korisnik")):
            r = _local_sql("SELECT COUNT(*) c FROM customers", _db_from_text(t))
            if r and r.get("ok") and r.get("rows"):
                return {"ok": True, "say": "Kupaca u %s: %s" % (_db_from_text(t), r["rows"][0][0]), "steps": 1, "fastpath": "sql_count"}
        # 4) remote
        if _re.search(r'\b(flot|cvor|node)', t) or (_re.search(r'\bmasin', t) and _re.search(r'\b(koliko|koje|lista|nas|nasa|nase|online|broj)\b', t)):
            r = try_fast_remote(raw)
            if r: return r
        # 5) SISTEM (link/identitet/kiss)
        if (_re.search(r'\blink\b', t) and _re.search(r'\b(koji|koja|koje|vodj|vo\u0111|glavn|ulaz|sistem|tvoj|vas|va\u0161|web|ui)\b', t)) or _re.search(r'\bko si\b|\bidentitet\b', t) or ("kiss the futur" in t):
            r = try_fast_sistem(raw)
            if r: return r
        # 6) FREE API
        if _re.search(r'\b(kurs|valut|vrijeme|vreme|metal|bakar|bakra|zlato|zlata|srebro|srebra|alocalnij|radio|olx|film|knjig|vijesti)', t):
            r = try_fast_freeapi(raw)
            if r: return r
        # 6b) GLAVNI GRAD (+ procenat) — deterministicki
        if "glavni grad" in t:
            _cp = try_fast_capital_pct(raw)
            if _cp:
                return _cp
        # 7) QR
        if _re.search(r'\b(qr|qrcode)\b', t):
            r = try_fast_qr(raw)
            if r: return r
        # 8) RESEARCH
        if _re.search(r'\b(istrazi|uporedi|dubinsko|research)\b', t):
            r = try_fast_research(raw)
            if r: return r
        # 9) WEB
        if _re.search(r'\b(pretrazi|guglaj|googleaj)\b|na internetu|na webu', t):
            r = try_fast_web(raw)
            if r: return r
        if _biz_fp_allowed() and _re.search(r'\bkupc', t) and _re.search(r'\b(nadji|trazi|trazi|ko je|kupac|kupca|kupcu|pretrazi)', t) \
           and not _re.search(r'(ponud|faktur|doc|excel|word|dokument|tabel)', t) and not (_re.search(r'\bipak\b', t) and _ponuda_has_items_hint(raw)):
            m = _re.search(r'kupc\w*\s+([0-9A-Za-z\.\-\u010d\u0107\u017e\u0161\u0111 &]{2,40})$', raw, _re.I) or _re.search(r'(?:nadji|trazi|pretrazi|ko je)\s+([0-9A-Za-z\.\-\u010d\u0107\u017e\u0161\u0111 &]{2,40})$', raw, _re.I)
            if m:
                q = m.group(1).strip().replace("'", "''")
                r = _local_sql("SELECT TOP 5 RTRIM(konto) konto, RTRIM(naziv) naziv, RTRIM(mjesto) mjesto FROM customers WHERE naziv LIKE '%%%s%%'" % q, "appdb")
                if r and r.get("ok") and r.get("rows"):
                    txt = " | ".join("%s %s (%s)" % (x[0], x[1], x[2]) for x in r["rows"][:5])
                    return {"ok": True, "say": "Kupci: " + txt, "steps": 1, "fastpath": "kupac"}
        ms = _re.search(r'\b([A-Za-z]{1,6}\d[\w./-]{1,14})\b', raw)
        if _biz_fp_allowed() and ms and _re.search(r'(cijen|cjen|kosta|zalih|stanju|lager|ima li|artikal)', t) \
           and not _re.search(r'(ponud|faktur|doc|word|excel|dokument|tabel)', t) and not _re.search(r"(promijeni|promeni|izmijeni|postavi|stavi|prebaci)\s+.*cijen", t):
            _rows = _artikal_full(ms.group(1))
            if _rows:
                return {"ok": True, "say": _artikal_say(_rows, [ms.group(1).upper()], naslov="Artikal"),
                        "steps": 1, "fastpath": "artikal", "engine": "db"}
    except Exception as _e:
        log("ROUTER_V2 greska: %s" % str(_e)[:120])
    return None


