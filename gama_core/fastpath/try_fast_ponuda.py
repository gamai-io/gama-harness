"""Extracted from gama_harness (gama_try_fast_ponuda); live harness context resolved at call time."""


def try_fast_ponuda(harness, text):
    h = harness
    _PONUDA_NEG = h._PONUDA_NEG
    _biz_fp_allowed = h._biz_fp_allowed
    _business_signal = h._business_signal
    _cur_sid_now = h._cur_sid_now
    _fastpath_off = h._fastpath_off
    _folda = h._folda
    _ponuda_context_req = h._ponuda_context_req
    _ponuda_ctx_items = h._ponuda_ctx_items
    _ponuda_drop_ctx = h._ponuda_drop_ctx
    _ponuda_execute = h._ponuda_execute
    _ponuda_has_items_hint = h._ponuda_has_items_hint
    _ponuda_last_get = h._ponuda_last_get
    _ponuda_plan = h._ponuda_plan
    _ponuda_words = h._ponuda_words
    _re = h._re
    log = h.log
    try_fast_ponuda_check = h.try_fast_ponuda_check
    try_fast_ponuda_compare = h.try_fast_ponuda_compare
    try:
        if _re.search(_PONUDA_NEG, str(text or "")):
            return None
    except Exception:
        pass
    if not _business_signal(text):  # BIZ_GATE_V1
        return None
    if _fastpath_off():
        return None
    if not _biz_fp_allowed():
        return None
    try:
        _tq = _folda(str(text or "").lower())
        if _re.search(r"\b(dodaj|povecaj|povećaj|stavi|ukupno|na)\b", _tq) and _re.search(r"\bkom(?:ad)?[ai]?\b", _tq):
            _rq = _ponuda_last_get(_cur_sid_now())
            if _rq and _rq.get("items") and len(_rq["items"]) == 1:
                _qm = _re.search(r"(?:ukupno|na|stavi|promijeni|prebaci|izmeni|izmijeni|azuriraj|ažuriraj)\s*(?:na\s*)?(\d{1,3})", _tq); _addm = _re.search(r"\b(?:dodaj|dodajte|jos|još)\b.*?(\d{1,3})", _tq)
                _q = (int(_addm.group(1)) + int(_rq["items"][0].get("qty") or 1)) if _addm else (int(_qm.group(1)) if _qm else (int(_rq["items"][0].get("qty") or 1) + 1))
                _it = _rq["items"][0]
                _st = "%s:%d" % (_it.get("code"), _q)
                _rr = _ponuda_execute((_rq.get("kupac") or {}).get("naziv") or "", _st, str(text or ""))
                if _rr.get("ok"):
                    _rr["fastpath"] = "ponuda_qty_ctx"
                    return _rr
    except Exception as _qe:
        log("PONUDA_QTY_CTX_V1 greska: %s" % str(_qe)[:140], "warn")
    """PONUDA_FAST_V2: ponuda iz prirodnog jezika -> plan (kupac + sve stavke), pa generisanje+provjera."""
    try:
        t = text if isinstance(text, str) else str(text)
        tf = _folda(t.lower())
        if _re.search(r"(?i)\b(posao|posla|zaposlen\w*|karijer\w*|konkurs|primjer\s+ponude|ponuda\s+posla|ruka\s+rada|tender)\b", tf) and not _re.search(r"(?i)(kupac|konto|\bKM\b|\d+\s*(kom|x)|cijena|faktur)", tf):
            return None
        _mail_want = bool(_re.search(r"(?i)(posalji|po[sš]alji|mail|mejl|email)", tf))
        _has_addr = bool(_re.search(r"[\w.\-]+@[\w.\-]+\.\w{2,}", t))
        if _re.search(r"(?i)(podsjetnik|podsjeti|zaka[zž]i|zakazi)", tf):
            return None
        if _mail_want and _has_addr:
            return None
        if _mail_want and not _has_addr:
            pass
        elif _re.search(r"(?i)(email|mejl)", tf) and not _re.search(r"(?i)^\s*(napravi|kreiraj)\s+ponudu\s*$", tf):
            return None
        if len(_re.findall(r"(?i)\b(napravi|kreiraj|zakazi|zaka[zž]i|posa[lš]ji|izra[cč]unaj|provjeri|uporedi)\b", tf)) >= 2:
            return None
        _pchk = try_fast_ponuda_check(t) or _ponuda_drop_ctx(t, _cur_sid_now()) or try_fast_ponuda_compare(t)
        if _pchk is not None:
            return _pchk
        if any(w in tf for w in ("word", "docx", "dokument", "document", "excel", "xlsx", "tabela", "spreadsheet",
                                  "draft", "nacrt", "napisi", "napi\u0161i", "prevedi", "prevod", "translate", "translation")):
            return None
        _sid = _cur_sid_now()
        if _re.search(r"moje\s+podatke|iz\s+razgovora|kao\s+kupac", tf) and not _re.search(r"kupac|konto|\b\d{5,}\b", tf):
            return None
        _qty_override = None
        _qm = _re.search(r"\b(\d{1,3})\s*(?:kom(?:ada)?|kom\.?|kos|pcs)\b", _ponuda_words(tf))
        if _qm:
            try:
                _qty_override = max(1, int(_qm.group(1)))
            except Exception:
                _qty_override = None
        if not any(w in tf for w in ("ponud", "predracun")):
            if _qty_override and (_ponuda_context_req(t) or _re.search(
                    r"\b(stavi|promijeni|prebaci|izmeni|izmijeni|azuriraj|a\u017euriraj|na)\b", tf)):
                _ctx = _ponuda_ctx_items(_sid, _qty_override)
                if _ctx:
                    log("PONUDA_QTY_CTX_V1: sid=%s kupac=%s stavke=%s" % (_sid, _ctx[0], _ctx[1]))
                    return _ponuda_execute(_ctx[0], _ctx[1], t)
            if not (_re.search(r"\bipak\b", tf) and _ponuda_has_items_hint(t) and _re.search(r"\bkupac|\bkonto|\bza\b", tf)): return None
        if _ponuda_context_req(t):
            _ctx = _ponuda_ctx_items(_sid, _qty_override)
            if _ctx:
                log("PONUDA_CTX_V1: sid=%s kupac=%s stavke=%s" % (_sid, _ctx[0], _ctx[1]))
                return _ponuda_execute(_ctx[0], _ctx[1], t)
        if not _ponuda_has_items_hint(t):
            return {"ok": True, "say": "Za ponudu mi trebaju kupac i stavke. Npr: \"ponuda za <kupac>, <sifra> x2\".", "steps": 1, "fastpath": "ponuda-ask"}
        p = _ponuda_plan(((((_ponuda_last_get(_sid) or {}).get("kupac") or {}).get("naziv") or "").strip() if (_ponuda_context_req(t) or _re.search(r"\bisti\s+kupac|\bistog\s+kupca|\bisti\s+komitent", tf)) else ""), t, t)
        if not p.get("ok"):
            return {"ok": False, "say": "Cannot create offer: %s." % p.get("err"),
                    "err": p.get("err"), "steps": 0, "fastpath": "ponuda-guard", "trajectory": []}
        stav = "|".join("%s:%s" % (x["code"], x["qty"]) for x in p["items"])
        _rr = _ponuda_execute(p["kupac"]["naziv"], stav, t)
        try:  # PONUDA_MAIL_NOADDR_V1: mail without an address -> do not send, ask for the address
            if isinstance(_rr, dict) and _rr.get("ok"):
                _mw = _re.search(r"(?i)(posalji|po[sš]alji|mail|mejl|email)", t)
                _ha = _re.search(r"[\w.\-]+@[\w.\-]+\.\w{2,}", t)
                if _mw and not _ha:
                    _rr["say"] = (str(_rr.get("say") or "").rstrip()
                                  + "\n\n**Mail nije poslan** (nemam email adresu). Reci adresu, npr. "
                                    "`posalji na ime@firma.ba`, pa saljem PDF.")
                    _rr["mail_pending_address"] = True
        except Exception:
            pass
        return _rr
    except Exception as e:
        log("try_fast_ponuda greska: %s" % e, "error")
        return None


