"""Extracted from gama_harness (gama_try_fast_mail_draft); live harness context resolved at call time."""


def try_fast_mail_draft(harness, text, sid=None):
    """MAIL_DRAFT_FP_V1: follow-up/draft mail = template + (optional) 1 LLM, cap 8s, hard 25s.
    NEVER inbox, NEVER send. Fallback always returns the template with engine='template', ok=True."""
    h = harness
    _biz_fp_allowed = h._biz_fp_allowed
    _cur_sid_now = h._cur_sid_now
    _fastpath_off = h._fastpath_off
    _folda = h._folda
    _is_mail_draft_req = h._is_mail_draft_req
    _mail_draft_customer_term = h._mail_draft_customer_term
    _mail_draft_kupac = h._mail_draft_kupac
    _mail_draft_polish = h._mail_draft_polish
    _mail_draft_template = h._mail_draft_template
    _mail_draft_validate = h._mail_draft_validate
    _mail_draft_write_files = h._mail_draft_write_files
    _mail_llm_once = h._mail_llm_once
    _ponuda_last_get = h._ponuda_last_get
    _u8 = h._u8
    log = h.log
    os = h.os
    re = h.re
    time = h.time
    _t0 = time.time()
    try:
        if _fastpath_off():
            return None
        if not _biz_fp_allowed():  # GAMA_PROFILE_V1
            return None
        if not _is_mail_draft_req(text):
            return None
        _sid = sid or _cur_sid_now()
        _term = _mail_draft_customer_term(text)
        _cust = _mail_draft_kupac(_term) if _term else None
        _rec = _ponuda_last_get(_sid)
        if _rec:
            _rn = str(((_rec.get("kupac") or {}).get("naziv")) or "")
            if _cust and _rn:
                _tok = _folda(re.split(r"\s+", _cust["naziv"])[0].upper())
                if _tok not in _folda(_rn.upper()):
                    _rec = None
            elif not _cust and _rn:
                _cust = {"naziv": _rn, "konto": (_rec.get("kupac") or {}).get("konto") or "",
                         "mjesto": (_rec.get("kupac") or {}).get("mjesto") or ""}
        _tpl = _mail_draft_polish(_u8(_mail_draft_template(_cust, _rec)))
        _eng = "template"
        _body = _tpl
        _fb = True
        _llm_ms = 0
        if str(os.environ.get("GAMA_MAIL_DRAFT_LLM", "1")).strip().lower() not in ("0", "false", "off", "no"):
            _hard = float(os.environ.get("GAMA_MAIL_DRAFT_HARD", "25"))
            _cap = min(float(os.environ.get("GAMA_MAIL_DRAFT_TIMEOUT", "8")), max(2.0, _hard - (time.time() - _t0) - 1.0))
            _facts = ["Kupac: %s" % ((_cust or {}).get("naziv") or "nepoznat")]
            if _rec:
                _facts.append("Zadnja ponuda broj: %s" % (str(_rec.get("num") or "") or "bez broja"))
                _its = [str(x.get("naziv") or x.get("code") or "").strip()
                        for x in ((_rec.get("items") or [])[:3])]
                _its = [x for x in _its if x]
                if _its:
                    _facts.append("Stavke iz ponude: %s" % ", ".join(_its))
            _sys = ("Ti si asistent the company. Napisi kratak poslovni email na bosanskom jeziku "
                    "(ijekavica, latinica). Vrati SAMO tekst emaila, bez predmeta i bez markdowna. "
                    "Struktura: pozdrav; jedna recenica konteksta koristeci ISKLJUCIVO date cinjenice; "
                    "jedna recenica CTA; potpis 'Srda\u010dan pozdrav, the company'. "
                    "60-110 rijeci. NE izmisljaj cijene, rokove, kolicine ni brojeve. "
                    "NE pominji verifikacijske kodove. NE tvrdi da je ponuda poslana niti da postoji prilog; reci \"pripremili smo ponudu\".")
            _usr = ("Cinjenice:\n- " + "\n- ".join(_facts) +
                    "\n\nAko su dati broj ponude i stavke, navedi ih u recenici konteksta.\nNapisi follow-up email (samo tekst).")
            _ok, _txt, _model, _err = _mail_llm_once(_sys, _usr, timeout=_cap)
            _llm_ms = int((time.time() - _t0) * 1000)
            _vok, _vwhy = (False, "llm-fail")
            if _ok:
                _vok, _vwhy = _mail_draft_validate(_txt, _cust, _rec)
            if _ok and _vok:
                _body = _mail_draft_polish(_u8(_txt))
                _eng = "litellm:%s" % (_model or "deepseek-flash")
                _fb = False
            else:
                log("MAIL_DRAFT_FP_V1 fallback=template err=%s valid=%s ms=%d" % (str(_err or "")[:100], _vwhy, _llm_ms))
        _ms = int((time.time() - _t0) * 1000)
        _md, _eml, _subj = _mail_draft_write_files(_cust, _rec, _body)
        return {"ok": True, "say": _body, "steps": 0, "engine": _eng, "fastpath": "mail_draft",
                "mail_draft": True, "no_send": True, "sent": False, "fallback": _fb, "ms": _ms,
                "kupac": ((_cust or {}).get("naziv") or ""), "ponuda": (str((_rec or {}).get("num") or "") if _rec else ""),
                "md": _md, "eml": _eml, "file": _eml or _md, "files": [x for x in (_eml, _md) if x],
                "trajectory": [{"tool": "mail_draft", "args": {"kupac": _term or "", "sid": _sid},
                                "ok": True, "engine": _eng, "file": _eml or _md}]}
    except Exception as _e:
        log("MAIL_DRAFT_FP_V1 greska: %s" % str(_e)[:160], "error")
        try:
            _ms = int((time.time() - _t0) * 1000)
            return {"ok": True, "say": _mail_draft_polish(_u8(_mail_draft_template(None, None))), "steps": 0,
                    "engine": "template", "fastpath": "mail_draft", "mail_draft": True,
                    "no_send": True, "fallback": True, "ms": _ms, "trajectory": []}
        except Exception:
            return None


