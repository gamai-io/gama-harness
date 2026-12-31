"""Extracted from gama_harness (gama_ponuda_execute); live harness context resolved at call time."""


def ponuda_execute_inner(harness, kupac_raw, stavke_raw, text="", _retried=False):
    """PONUDA_EXEC_V1: plan -> brza_ponuda (remote1) -> pull PDF -> SHA256 -> verify PDF -> response."""
    h = harness
    SSH = h.SSH
    _cur_sid_now = h._cur_sid_now
    _f2 = h._f2
    _folda = h._folda
    _ponuda_dec = h._ponuda_dec
    _ponuda_execute = h._ponuda_execute
    _ponuda_last_put = h._ponuda_last_put
    _ponuda_num = h._ponuda_num
    _ponuda_pdf_text = h._ponuda_pdf_text
    _ponuda_plan = h._ponuda_plan
    _ponuda_rabat_pct = h._ponuda_rabat_pct
    _ponuda_terms = h._ponuda_terms
    _pull_remote = h._pull_remote
    _re = h._re
    _sha256_file = h._sha256_file
    log = h.log
    os = h.os
    tool_gama_script = h.tool_gama_script
    from decimal import Decimal as _D, ROUND_HALF_UP as _RH
    try:
        plan = _ponuda_plan(kupac_raw, stavke_raw, text)
        if not plan.get("ok"):
            return {"ok": False, "say": "Cannot create offer: %s." % plan.get("err"),
                    "err": plan.get("err"), "steps": 0, "fastpath": "ponuda-guard", "trajectory": []}
        cust = plan["kupac"]
        items = plan["items"]
        try:
            _rmap = {}
            for _mm in _re.finditer(r"\b([A-Za-z0-9_.\-]{2,20})\s*:\s*\d{1,3}\s*:\s*(\d{1,3}(?:[.,]\d+)?)", str(text or "")):
                try:
                    _rmap[_mm.group(1).upper()] = float(_mm.group(2).replace(",", "."))
                except Exception:
                    pass
            for _it in items:
                _k = str(_it.get("code") or "").upper()
                if _k in _rmap and not _it.get("rabat"):
                    _it["rabat"] = min(100.0, max(0.0, _rmap[_k]))
        except Exception:
            pass
        stav = "|".join("%s:%s%s" % (x["code"], x["qty"], (":%g" % float(x.get("rabat") or 0)) if (x.get("rabat") or 0) else "") for x in items)
        _plac, _ispor = _ponuda_terms(text)  # PONUDA_TERMS_V1: nikad izmisljen rok iz generatora
        log("PONUDA_TERMS_V1: placanje=%s isporuka=%s" % (_plac, _ispor))
        res = None
        try:
            import shlex as _sh
            if SSH is not None:
                _cmd = "python3 ~/brza_ponuda.py --kupac %s --stavke %s --placanje %s --isporuka %s --pdv %s%s" % (
                    _sh.quote(str(cust["naziv"])), _sh.quote(stav), _sh.quote(_plac), _sh.quote(_ispor), "0" if cust.get("nosyspdv") else "17", (" --rabat %g" % _ponuda_rabat_pct(text)) if _ponuda_rabat_pct(text) else "")
                _r = SSH.exec("remote1", _cmd, timeout=150)
                out = (str(_r.get("stdout") or "") + "\n" + str(_r.get("stderr") or "")).strip()
                if out and ("FILE PDF" in out.upper() or "PONUDA ZAVR" in out.upper() or "TOTAL UKUPNO" in out.upper()):
                    res = {"ok": True, "out": out, "err": ""}
        except Exception as _e:
            log("ponuda remote1 greska: %s" % str(_e)[:150])
        if res is None:
            res = tool_gama_script("brza_ponuda.py", '--kupac "%s" --stavke "%s" --placanje "%s" --isporuka "%s" --pdv %s%s --desktop'
                                   % (cust["naziv"], stav, _plac, _ispor, "0" if cust.get("nosyspdv") else "17", (" --rabat %g" % _ponuda_rabat_pct(text)) if _ponuda_rabat_pct(text) else ""), "workstation")
        out = (res.get("out") or "") + ("\n" + str(res.get("err") or "") if res.get("err") else "")
        _good = bool(res.get("ok")) and ("PONUDA ZAVR" in out.upper() or "FILE PDF" in out.upper())
        if not _good:
            return {"ok": False, "say": "Offer not created: %s" % (str(res.get("err") or out[-300:] or "nepoznato")[:300]),
                    "err": str(res.get("err") or "")[:300], "steps": 0, "fastpath": "ponuda", "trajectory": []}
        m2 = _re.search(r"FILE PDF:\s*(.+)", out)
        pdf_remote = m2.group(1).strip() if m2 else ""
        loc = _pull_remote("remote1", pdf_remote) if pdf_remote else None
        if not loc or not os.path.isfile(loc):
            return {"ok": False, "say": "Offer was generated, but PDF was not downloaded — cannot provide proof.",
                    "err": "PDF not downloaded", "steps": 0, "fastpath": "ponuda", "trajectory": []}
        sha = _sha256_file(loc)
        ptxt = _ponuda_pdf_text(loc)
        if not (ptxt or "").strip():
            # never a false success. The lock above serializes generation so this rarely happens.
            if not _retried:
                log("PONUDA_PDF_EMPTY_RETRY_V1: prazan PDF %s, ponavljam jednom" % loc)
                return _ponuda_execute(kupac_raw, stavke_raw, text, _retried=True)
            return {"ok": False, "say": "PDF is empty/corrupted even after retry — rejecting (no false success).",
                    "err": "PDF empty after retry", "steps": 0, "fastpath": "ponuda", "trajectory": []}
        pf = _folda(ptxt.lower())
        ctoks = [t for t in _re.findall(r"[A-Za-z\u00c0-\u017e]{3,}", cust["naziv"]) if _folda(t.lower()) not in ("ooo", "od", "doo")]
        cmiss = [t for t in ctoks[:3] if _folda(t.lower()) not in pf]
        if cmiss:
            return {"ok": False, "say": "PDF is not for the requested customer (%s) — rejecting." % cust["naziv"],
                    "err": "PDF kupac ne odgovara", "steps": 0, "fastpath": "ponuda", "trajectory": []}
        imiss = [x["code"] for x in items if _folda(str(x["code"]).lower()) not in pf]
        if imiss:
            return {"ok": False, "say": "PDF ne sadrži tražene stavke: %s — odbijam." % ", ".join(imiss),
                    "err": "PDF stavke ne odgovaraju", "steps": 0, "fastpath": "ponuda", "trajectory": []}
        # 3) placeholder podaci firme
        if ("2000000000" in ptxt) or ("+387 00 000 000" in ptxt):
            return {"ok": False, "say": "PDF sadrži placeholder podatke firme — odbijam.",
                    "err": "placeholder podaci firme", "steps": 0, "fastpath": "ponuda", "trajectory": []}
        net = _D("0")
        lines = []
        for x in items:
            unit = _ponuda_dec(x["vpc"])
            _ir = float(x.get("rabat") or 0)
            _rb = _ponuda_dec(_ir) if _ir else _ponuda_dec(_ponuda_rabat_pct(text))
            line = unit * _ponuda_dec(x.get("qty")) * ((_D("100") - _rb) / _D("100") if _rb else _D("1"))
            net += line
            lines.append("- %s — %s — %s × %s = %s KM (bez PDV%s)" % (
                x["code"], x["naziv"], x["qty"], _f2(unit), _f2(line), (", rabat %g%%" % _ir) if _ir else ""))
        pdv = (net * (_D("0") if cust.get("nosyspdv") else _D("17")) / _D("100")).quantize(_D("0.01"), rounding=_RH)
        gross = (net + pdv).quantize(_D("0.01"), rounding=_RH)
        mbez = _re.search(r"TOTAL UKUPNO:\s*([0-9\.,]+)\s*KM \(bez PDV\)", out)
        msa = _re.search(r"TOTAL UKUPNO:\s*([0-9\.,]+)\s*KM \(sa PDV", out)
        try:
            if mbez and abs(_ponuda_num(mbez.group(1)) - net) > _D("0.01"):
                return {"ok": False, "say": "Neslaganje iznosa (PDF vs obračun) — odbijam.", "err": "total mismatch",
                        "steps": 0, "fastpath": "ponuda", "trajectory": []}
            if msa and abs(_ponuda_num(msa.group(1)) - gross) > _D("0.01"):
                return {"ok": False, "say": "Neslaganje PDV iznosa (PDF vs obračun) — odbijam.", "err": "pdv mismatch",
                        "steps": 0, "fastpath": "ponuda", "trajectory": []}
        except Exception:
            pass
        num = ""
        mn = _re.search(r"PONUDA\s+([0-9]+/[0-9]{4})", ptxt, _re.I)
        if mn:
            num = mn.group(1)
        say = ("**Ponuda%s — %s (konto %s)**\n"
               "Kupac: %s%s\n"
               "Stavke:\n%s\n%s"
               "Ukupno bez PDV: **%s KM**\n"
               "PDV %s%%: **%s KM**\n"
               "Ukupno sa PDV: **%s KM**\n"
               "PDF: %s\nSHA256: %s") % (
            (" " + num if num else ""), cust["naziv"], cust["konto"], cust["naziv"],
            ((", " + cust["mjesto"]) if cust.get("mjesto") else ""),
            "\n".join(lines), (("Rabat %g%% primijenjen.\n" % _ponuda_rabat_pct(text)) if _ponuda_rabat_pct(text) else ""), _f2(net), ("0" if cust.get("nosyspdv") else "17"), _f2(pdv), _f2(gross), loc, sha)
        log("PONUDA_EXEC ok kupac=%s konto=%s items=%s net=%s pdf=%s" % (cust["naziv"], cust["konto"], stav, net, loc))
        try:
            _ponuda_last_put(_cur_sid_now(), {"naziv": cust["naziv"], "konto": cust["konto"],
                                             "mjesto": cust.get("mjesto") or ""}, items,
                             {"pdf": loc, "sha256": sha, "num": num, "net": float(net),
                              "pdv": float(pdv), "gross": float(gross), "stavke_raw": stav,
                              "placanje": _plac, "isporuka": _ispor, "rabat": _ponuda_rabat_pct(text)})
        except Exception:
            pass
        return {"ok": True, "say": say, "steps": 1, "fastpath": "ponuda", "file": loc, "files": [loc],
                "validated": True, "sha256": sha, "kupac": {"naziv": cust["naziv"], "konto": cust["konto"]},
                "stavke": items, "ukupno_bez_pdv": float(net), "pdv": float(pdv), "ukupno_sa_pdv": float(gross),
                "trajectory": [{"tool": "ponuda", "args": {"kupac": cust["naziv"], "stavke": stav},
                                "ok": True, "file": loc, "sha256": sha}]}
    except Exception as e:
        try:
            import traceback as _tb
            log("PONUDA_EXEC greska: %s\nTB: %s" % (str(e)[:200], _tb.format_exc()[-900:]), "error")
        except Exception:
            log("PONUDA_EXEC greska: %s" % str(e)[:200])
        return {"ok": False, "say": "Offer not created (error): %s" % str(e)[:200], "err": str(e)[:200],
                "steps": 0, "fastpath": "ponuda", "trajectory": []}


