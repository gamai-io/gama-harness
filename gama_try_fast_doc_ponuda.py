"""Extracted from gama_harness (gama_try_fast_doc_ponuda); live harness context resolved at call time."""


def try_fast_doc_ponuda(harness, text):
    """DOC_PONUDA_FP_V1 (2026-10-21, T2_b2b #5): 'napravi Word sa tom ponudom' -> FROM the LAST offer.
    Does not ask for re-entry and does not return 'kupac nije nadjen'."""
    h = harness
    _biz_fp_allowed = h._biz_fp_allowed
    _cur_sid_now = h._cur_sid_now
    _f2 = h._f2
    _folda = h._folda
    _ponuda_dec = h._ponuda_dec
    _ponuda_last_get = h._ponuda_last_get
    _re = h._re
    log = h.log
    make_doc = h.make_doc
    if not _biz_fp_allowed():  # GAMA_PROFILE_V1
        return None
    from decimal import Decimal as _D, ROUND_HALF_UP as _RH
    try:
        t = text if isinstance(text, str) else str(text)
        tf = _folda(t.lower())
        if not _re.search(r"\b(word|docx|dokument|document|excel|xlsx)\b", tf):
            return None
        if not _re.search(r"\b(ponud\w*|predracun\w*)\b", tf) and not _ponuda_last_get(_cur_sid_now()):
            return None
        if _re.search(r"\b[0-9a-z]{3,14}\s*[:x]\s*\d+", tf):
            return None
        rec = _ponuda_last_get(_cur_sid_now())
        if not rec:
            return None
        cust = rec.get("kupac") or {}
        items = rec.get("items") or []
        cols = ["Sifra", "Naziv", "JM", "Kol.", "Cijena (KM)", "Iznos (KM)"]
        rows = []
        net = _D("0"); _rb = _ponuda_dec(rec.get("rabat") or 0); _rbf = ((_D("100") - _rb) / _D("100")) if _rb else _D("1")
        for x in items:
            try:
                qty = int(x.get("qty") or 0)
            except Exception:
                qty = 0
            try:
                unit = _ponuda_dec(x.get("vpc") or 0)
            except Exception:
                unit = _D("0")
            line = unit * _D(str(qty)) * _rbf
            net += line
            rows.append([x.get("code"), x.get("naziv"), x.get("jm") or "KOM", qty, _f2(unit * _rbf), _f2(line)])
        try:
            pdv = _ponuda_dec(rec.get("pdv")) if rec.get("pdv") is not None else (net * _D("17") / _D("100")).quantize(_D("0.01"), rounding=_RH)
            gross = _ponuda_dec(rec.get("gross")) if rec.get("gross") is not None else (net + pdv).quantize(_D("0.01"), rounding=_RH)
            net_s = _ponuda_dec(rec.get("net")) if rec.get("net") is not None else net
        except Exception:
            net_s = net
            pdv = (net * _D("17") / _D("100")).quantize(_D("0.01"), rounding=_RH)
            gross = (net + pdv).quantize(_D("0.01"), rounding=_RH)
        rows.append(["", "", "", "", "UKUPNO bez PDV", _f2(net_s)])
        rows.append(["", "", "", "", "PDV 17%", _f2(pdv)])
        rows.append(["", "", "", "", "UKUPNO sa PDV", _f2(gross)])
        title = "Ponuda%s — %s" % ((" " + str(rec.get("num"))) if rec.get("num") else "", cust.get("naziv") or "")
        paras = ["Kupac: %s" % (cust.get("naziv") or "?"),
                 "Konto: %s" % (cust.get("konto") or "?")]
        if cust.get("mjesto"):
            paras.append("Mjesto: %s" % cust.get("mjesto"))
        paras.append("Rok isporuke: po dogovoru")
        paras.append("Placanje: po dogovoru" + (("  |  Rabat: %g%%" % float(rec.get("rabat"))) if rec.get("rabat") else ""))
        paras.append("")
        kind = "xlsx" if ("excel" in tf or "xlsx" in tf) else "docx"
        r = make_doc(kind=kind, title=title, paras=paras, cols=cols, rows=rows)
        if not (r and r.get("ok")):
            return {"ok": False, "say": "Document not created: %s" % str((r or {}).get("err"))[:200],
                    "err": str((r or {}).get("err"))[:200], "steps": 0, "fastpath": "doc_ponuda", "trajectory": []}
        pth = r.get("path")
        log("DOC_PONUDA_FP_V1: %s (%s stavki)" % (pth, len(items)))
        return {"ok": True, "say": ("Dokument napravljen iz zadnje ponude%s — %s\nStavke: %d\nUkupno sa PDV: **%s KM**\n[FILE: %s]"
                                    % ((" " + str(rec.get("num"))) if rec.get("num") else "", cust.get("naziv") or "",
                                       len(items), _f2(gross), pth)),
                "steps": 1, "fastpath": "doc_ponuda", "file": pth, "files": [pth],
                "trajectory": [{"tool": "make_doc", "args": {"kind": kind, "title": title}, "ok": True, "file": pth}]}
    except Exception as _e:
        log("DOC_PONUDA_FP_V1 greska: %s" % str(_e)[:150])
        return None


