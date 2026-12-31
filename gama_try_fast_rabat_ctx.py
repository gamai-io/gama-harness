"""Extracted from gama_harness (gama_try_fast_rabat_ctx); live harness context resolved at call time."""


def try_fast_rabat_ctx(harness, text, hist=None):
    """RABAT_CTX_V1: 'if I take N pieces, what's the discount' -> Decimal, VAT once, margin is NOT VAT."""
    h = harness
    _cur_sid_now = h._cur_sid_now
    _f2 = h._f2
    _folda = h._folda
    _ponuda_last_get = h._ponuda_last_get
    _ponuda_num = h._ponuda_num
    _ponuda_sql = h._ponuda_sql
    _re = h._re
    log = h.log
    try:
        t = _folda(str(text or "").lower())
        if not _re.search(r"\b(rabat|popust|skonto)\b", t):
            return None
        mq = _re.search(r"(?<!\d)(\d{1,3})\s*(?:kom(?:ada)?|kos|pcs)\b", t)
        if not mq:
            return None
        qty = int(mq.group(1))
        if qty <= 0 or qty > 1000:
            return None
        mr = _re.search(r"\b(?:rabat|popust|skonto)\w*[^\n]{0,20}?(\d{1,2}(?:[.,]\d+)?)\s*%", t) or _re.search(r"(\d{1,2}(?:[.,]\d+)?)\s*%\s*(?:rabat|popust|skonto)\w*", t) or _re.search(r"(\d{1,2}(?:[.,]\d+)?)\s*%", t)
        rate = None
        if mr:
            try:
                rate = float(mr.group(1).replace(",", "."))
            except Exception:
                rate = None
        code = None
        unit = None
        for m in list(hist or [])[-10:][::-1]:
            c = str((m or {}).get("content") or "")
            _cands = []
            for mm in _re.finditer(r"([A-Za-z0-9][A-Za-z0-9_.\-]{2,14})[^\n]{0,120}?(\d+)\s*[x\u00d7*]\s*([\d\.,]+)\s*=\s*([\d\.,]+)\s*KM", c):
                try:
                    _cands.append((mm.group(1).upper(), _ponuda_num(mm.group(3)), int(mm.group(2))))
                except Exception:
                    pass
            for mm in _re.finditer(r"([A-Za-z0-9][A-Za-z0-9_.\-]{2,14})[^\n]{0,120}?(\d+)\s*[x\u00d7*]\s*([\d\.,]+)\s*KM", c):
                try:
                    _cands.append((mm.group(1).upper(), _ponuda_num(mm.group(3)), int(mm.group(2))))
                except Exception:
                    pass
            for mm in _re.finditer(r"([A-Za-z0-9][A-Za-z0-9_.\-]{2,14})\s*x\s*(\d+)\s*-\s*([\d\.,]+)\s*KM", c):
                try:
                    _cands.append((mm.group(1).upper(), _ponuda_num(mm.group(3)), int(mm.group(2))))
                except Exception:
                    pass
            if not _cands:
                m1 = _re.search(r"(?:\u0160ifra|Sifra)\s*:?\s*([A-Z0-9][A-Z0-9_.\-]{2,20})", c)
                m1b = _re.search(r"^\s*[-*]?\s*([A-Za-z0-9][A-Za-z0-9_.\-]{2,14})\s+[\u2014-]", c, _re.M)
                m3 = _re.search(r"([\d]{1,3}(?:\.[\d]{3})*(?:,\d{2})|\d+(?:[.,]\d{2})?)\s*KM", c)
                if (m1 or m1b) and m3:
                    try:
                        _cands.append(((m1.group(1) if m1 else m1b.group(1)).upper(), _ponuda_num(m3.group(1)), 1))
                    except Exception:
                        pass
            if _cands:
                _best = max(_cands, key=lambda x: float(x[1]) * int(x[2]))
                code, unit = _best[0], _best[1]
                break
        if not code or not unit or unit <= 0:
            _stq = _ponuda_last_get(_cur_sid_now())
            _its = (_stq or {}).get("items") or []
            if _its:
                def _val(x):
                    try:
                        return float(x.get("vpc") or 0) * int(x.get("qty") or 1)
                    except Exception:
                        return 0.0
                _it = max(_its, key=_val)
                code = str(_it.get("code") or "")
                unit = _ponuda_num(_it.get("vpc"))
        if not code or not unit or unit <= 0:
            return None
        rows = _ponuda_sql("SELECT TOP 1 LTRIM(RTRIM(sifmat)), LTRIM(RTRIM(nazivmat)), vpc FROM mat "
                           "WHERE UPPER(LTRIM(RTRIM(sifmat))) COLLATE Latin1_General_CI_AI = '%s'" % code.replace("'", "''"))
        name = rows[0][1] if rows else code
        vpc = _ponuda_num(rows[0][2]) if rows else None
        from decimal import Decimal as _D, ROUND_HALF_UP as _RH

        def _r(x):
            return float(_D(str(x)).quantize(_D("0.01"), rounding=_RH))

        base = _D(str(unit)) * _D(str(qty))
        rates = [rate] if (rate is not None and rate > 0) else [5.0, 10.0, 15.0]
        lines = ["**Rabat za %d × %s (%s)**" % (qty, code, name),
                 "- Prodajna cijena bez PDV: %s KM/kom → **%s KM**" % (_f2(unit), _f2(base))]
        for rr in rates:
            R = _D(str(rr))
            neto = (base * (_D("1") - R / _D("100"))).quantize(_D("0.01"), rounding=_RH)
            pdv = (neto * _D("17") / _D("100")).quantize(_D("0.01"), rounding=_RH)
            gross = (neto + pdv).quantize(_D("0.01"), rounding=_RH)
            lines.append("- Rabat %s%% → osnovica (bez PDV) **%s KM**, PDV 17%% **%s KM**, sa PDV **%s KM**"
                         % (_f2(rr), _f2(neto), _f2(pdv), _f2(gross)))
        lines.append("- PDV je obračunat JEDNOM (17% na osnovicu bez PDV).")
        if vpc is not None and vpc > 0:
            lines.append("- Marža: nabavna cijena nije data — ne prikazujem maržu (marža nije PDV; formula je (prodajna−nabavna)/prodajna×100).")
        else:
            lines.append("- Marža: nabavna cijena nije data — marža se ne može izračunati (nije PDV).")
        return {"ok": True, "say": "\n".join(lines), "steps": 0, "engine": "math", "fastpath": "rabat"}
    except Exception as e:
        log("try_fast_rabat_ctx greska: %s" % str(e)[:150])
        return None


