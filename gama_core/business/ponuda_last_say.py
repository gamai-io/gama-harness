"""Extracted from gama_harness (gama_ponuda_last_say); live harness context resolved at call time."""


def ponuda_last_say(harness, rec, note=""):
    """PONUDA_LAST_SAY_V1: exact quote of the last offer (without any state change)."""
    h = harness
    _f2 = h._f2
    _ponuda_dec = h._ponuda_dec
    from decimal import Decimal as _D, ROUND_HALF_UP as _RH
    cust = rec.get("kupac") or {}
    items = rec.get("items") or []
    net = _D("0"); _rb = _ponuda_dec(rec.get("rabat") or 0); _rbf = ((_D("100") - _rb) / _D("100")) if _rb else _D("1")
    lines = []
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
        lines.append("- %s — %s — %s × %s = %s KM (bez PDV)" % (
            x.get("code"), x.get("naziv"), qty, _f2(unit * _rbf), _f2(line)))
    try:
        net_s = _ponuda_dec(rec.get("net")) if rec.get("net") is not None else net
        pdv_s = _ponuda_dec(rec.get("pdv")) if rec.get("pdv") is not None else (net * _D("17") / _D("100")).quantize(_D("0.01"), rounding=_RH)
        gross_s = _ponuda_dec(rec.get("gross")) if rec.get("gross") is not None else (net + pdv_s).quantize(_D("0.01"), rounding=_RH)
    except Exception:
        net_s, pdv_s, gross_s = net, (net * _D("17") / _D("100")).quantize(_D("0.01"), rounding=_RH), net
    num = str(rec.get("num") or "")
    parts = ["**Zadnja ponuda%s — %s (konto %s)**" % ((" " + num if num else ""), cust.get("naziv") or "?", cust.get("konto") or "?"),
             "Stavke:", "\n".join(lines) if lines else "- (nema stavki)",
             "Ukupno bez PDV: **%s KM**" % _f2(net_s),
             "PDV 17%%: **%s KM**" % _f2(pdv_s),
             "Ukupno sa PDV: **%s KM**" % _f2(gross_s)]
    if rec.get("pdf"):
        parts.append("PDF: %s" % rec.get("pdf"))
    if rec.get("sha256"):
        parts.append("SHA256: %s" % rec.get("sha256"))
    if note:
        parts.append(note)
    return "\n".join(parts)


