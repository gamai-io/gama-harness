"""Extracted from gama_harness (try_fast_ponuda_info) into gama_core.fastpath.try_fast_ponuda_info; live harness context resolved at call time."""


def try_fast_ponuda_info(harness, text):
    h = harness
    _business_signal = h._business_signal
    _cur_sid_now = h._cur_sid_now
    _fastpath_off = h._fastpath_off
    _ponuda_info_req = h._ponuda_info_req
    _ponuda_last_get = h._ponuda_last_get
    _re = h._re
    log = h.log
    try_fast_ponuda_compare = h.try_fast_ponuda_compare
    if not _business_signal(text):  # BIZ_GATE_V1
        return None
    if _fastpath_off():
        return None
    try:
        if _re.search(r"(?i)\b(posao|posla|zaposlen\w*|karijer\w*|konkurs|primjer\s+ponude|ponuda\s+posla)\b", str(text)) and not _re.search(r"(?i)(kupac|konto|\bKM\b|\d+\s*(kom|x)|faktur)", str(text)):
            return None
        _cmpc = try_fast_ponuda_compare(text)
        if _cmpc is not None:
            return _cmpc
        if not _ponuda_info_req(text):
            return None
        rec = _ponuda_last_get(_cur_sid_now())
        if not rec:
            return {"ok": True, "say": "No quote in this session. Tell me the customer and items, and I'll create it.", "steps": 1, "fastpath": "ponuda-info", "trajectory": []}
        cust = rec.get("kupac") or {}
        items = rec.get("items") or []
        stav = ", ".join("%s x%s" % (x.get("code"), x.get("qty") or 1) for x in items[:10])
        say = "**Zadnja ponuda%s** — kupac %s (konto %s)" % ((" " + str(rec.get("num"))) if rec.get("num") else "", cust.get("naziv") or "-", cust.get("konto") or "-")
        if stav:
            say += "\nStavke: " + stav
        if rec.get("gross") is not None:
            say += "\nUkupno sa PDV: %.2f KM" % float(rec.get("gross"))
        if rec.get("pdf"):
            say += "\nPDF: " + str(rec.get("pdf"))
        return {"ok": True, "say": say, "steps": 1, "fastpath": "ponuda-info",
                "ponuda": {"num": rec.get("num"), "kupac": cust, "items": items, "pdf": rec.get("pdf"), "gross": rec.get("gross")}, "trajectory": []}
    except Exception as e:
        log("PONUDA_INFO_V1 greska: %s" % str(e)[:140], "warn")
        return None

