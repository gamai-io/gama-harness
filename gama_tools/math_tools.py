"""gama_tools/math_tools.py — business calculation (extracted from monolith, SPLIT phase 3).

`num` is the number parser (the harness passes `_ponuda_num` to keep semantics identical).
"""

from decimal import Decimal as D, ROUND_HALF_UP


def _default_num(x):
    if x in (None, "", "None"):
        return None
    s = str(x).strip().replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", ".")
    return D(s)


def kalkul(cijena, rabat=None, pdv=17, vpc=None, cijena_sa_pdv=None, num=None):
    """KALKUL_V1: discount, VAT, margin — Decimal semantics (same as ponuda)."""
    _num = num or _default_num

    def _r(x):
        return float(D(x).quantize(D("0.01"), ROUND_HALF_UP))

    c = _num(cijena)
    r = _num(rabat)
    p = _num(pdv)
    v = _num(vpc)
    out = {}
    try:
        _bruto = _num(cijena_sa_pdv)
        if c is None and _bruto is not None and p is not None:
            c = _bruto / (D(1) + p / D(100))
            out["interpretacija"] = "cijena_sa_pdv (bruto)"
        if c is None:
            return {"ok": False, "err": "kalkul: daj cijena ili cijena_sa_pdv"}
        neto0 = c
        if r is not None:
            popust = neto0 * r / D(100)
            neto = neto0 - popust
            out["popust_km"] = _r(popust)
        else:
            neto = neto0
        out["osnovica_bez_pdv"] = _r(neto)
        if p is not None:
            out["pdv_km"] = _r(neto * p / D(100))
            out["ukupno_sa_pdv"] = _r(neto * (D(1) + p / D(100)))
        if v is not None:
            marza = neto - v
            out["vpc"] = _r(v)
            out["marza_km"] = _r(marza)
            out["marza_pct_na_vpc"] = _r(marza / v * D(100)) if v else None
            out["marza_pct_na_prodaju"] = _r(marza / neto * D(100)) if neto else None
            out["ispod_vpc"] = bool(marza < 0)
        if cijena_sa_pdv is not None and p is not None:
            bruto = _num(cijena_sa_pdv)
            osn = bruto / (D(1) + p / D(100))
            out["ako_je_bruto"] = {"osnovica": _r(osn), "pdv": _r(bruto - osn)}
        return {"ok": True, "rezultat": out, "pdv_stopa": float(p) if p is not None else None}
    except Exception as e:
        return {"ok": False, "err": "kalkul: %s" % str(e)[:150]}
