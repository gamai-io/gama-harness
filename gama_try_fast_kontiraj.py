"""Extracted from gama_harness (gama_try_fast_kontiraj); live harness context resolved at call time."""


def try_fast_kontiraj(harness, text):
    h = harness
    _business_signal = h._business_signal
    _folda = h._folda
    _ponuda_num = h._ponuda_num
    _re = h._re
    if not _business_signal(text):  # BIZ_GATE_V1
        return None
    """KONTIRAJ_FP_V1: 'kontiraj 1000 prodaja' -> kontni parovi (PDV 17% BiH)."""
    try:
        t = _folda(str(text or "").lower())
        if not _re.search(r"\b(kontiraj|kontiranje|proknjiz|proknjiž)\w*", t):
            return None
        _amt_re = r"\d{1,3}(?:[ .]\d{3})+(?:,\d{1,2})?|\d+(?:[.,]\d{1,2})?"
        m = _re.search(r"(" + _amt_re + r")\s*(?:km|bam|eur)\b", t)
        if not m:
            m = _re.search(r"(?:kontiraj\w*|kontiranje|proknjiz\w*)\s+(?:iznos\s+)?(" + _amt_re + r")", t)
        if not m:
            m = _re.search(r"(" + _amt_re + r")", t)
        if not m:
            return None
        _raw_amt = m.group(1)
        if _re.match(r"^\d{1,3}(?:\.\d{3})+$", _raw_amt):
            _raw_amt = _raw_amt.replace(".", "")
        elif _re.match(r"^\d{1,3}(?: \d{3})+$", _raw_amt):
            _raw_amt = _raw_amt.replace(" ", "")
        try:
            amt = float(_ponuda_num(_raw_amt))
        except Exception:
            return None
        if amt <= 0:
            return None
        vrsta = "nabavka" if _re.search(r"\b(nabavk|ulaz|kupovin|trosk|troškov)", t) else "prodaja"
        bruto = bool(_re.search(r"\b(sa\s*pdv|bruto|ukupno\s*sa)\b", t))
        _rate = 17.0
        _rm = _re.search(r"\bpdv\w*\s*(?:stopa\s*)?(\d{1,2})\s*%", t) or _re.search(r"\b(\d{1,2})\s*%\s*pdv\b", t)
        if _rm:
            _rate = float(_rm.group(1))
        elif _re.search(r"(?:oslobodjen\w*|oslobođen\w*|nulti|\b0\s*%)", t):
            _rate = 0.0
        if bruto:
            neto = amt / (1 + _rate / 100.0)
            pdv = amt - neto
        else:
            neto = amt
            pdv = amt * _rate / 100.0
        if vrsta == "prodaja":
            par = [("2011", "Kupci", "D", neto), ("6110", "Prihodi od prodaje", "P", neto),
                   ("2011", "Kupci", "D", pdv), ("2701", "PDV obaveza", "P", pdv)]
        else:
            par = [("6500", "Nabavna vrijednost", "D", neto), ("2201", "Dobavljaci", "P", neto),
                   ("2700", "PDV u ulaznim racunima", "D", pdv), ("2201", "Dobavljaci", "P", pdv)]
        lines = ["**Kontiranje (%s, PDV %g%% BiH):**" % (vrsta, _rate),
                 "- Osnovica: **%.2f KM** | PDV: **%.2f KM** | Ukupno: **%.2f KM**" % (neto, pdv, neto + pdv)]
        for k, n, st, v in par:
            if not v:
                continue
            lines.append("- %s %s — %s **%.2f KM**" % (k, n, "duguje" if st == "D" else "potrazuje", v))
        if not bruto:
            lines.append("\nPretpostavka: iznos je **bez PDV-a**. Ako je bruto, reci „sa PDV“.")
        return {"ok": True, "say": "\n".join(lines), "steps": 1, "fastpath": "kontiraj",
                "trajectory": [{"tool": "kontiraj", "args": {"iznos": neto, "vrsta": vrsta}, "ok": True}]}
    except Exception:
        return None


