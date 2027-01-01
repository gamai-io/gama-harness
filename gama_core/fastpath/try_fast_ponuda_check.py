"""Extracted from gama_harness (try_fast_ponuda_check) into gama_core.fastpath.try_fast_ponuda_check; live harness context resolved at call time."""


def try_fast_ponuda_check(harness, text):
    h = harness
    _biz_fp_allowed = h._biz_fp_allowed
    _business_signal = h._business_signal
    _cur_sid_now = h._cur_sid_now
    _folda = h._folda
    _ponuda_last_get = h._ponuda_last_get
    _ponuda_last_say = h._ponuda_last_say
    _re = h._re
    log = h.log
    if not _business_signal(text):  # BIZ_GATE_V1
        return None
    """PONUDA_CHECK_V1 (2026-10-21, T2_b2b #2): 'provjeri/citiraj/pokazi ponudu' = READ-ONLY.
    Cita zadnju ponudu iz _ponuda_last.json; NIKAD ne pravi novu ponudu i ne mijenja stanje."""
    if not _biz_fp_allowed():  # GAMA_PROFILE_V1
        return None
    try:
        t = text if isinstance(text, str) else str(text)
        tf = _folda(t.lower())
        if not _re.search(r"\b(provjeri|provjerite|citiraj|citirajte|pokazi|prikazi|koje su|sta je u|sta sadrzi)\b", tf):
            return None
        if not _re.search(r"\b(ponud\w*|predracun\w*)\b", tf):
            return None
        if _re.search(r"\b(napravi|napravite|kreiraj|kreirajte|nova\s+ponuda|novu\s+ponudu|generisi|izradi)\b", tf):
            return None
        rec = _ponuda_last_get(_cur_sid_now())
        if not rec:
            return {"ok": False, "steps": 0, "fastpath": "ponuda_check", "read_only": True,
                    "say": "No offer in this session to verify (none was created)."
                           "Nista nije mijenjano — reci za koga da napravim ponudu i koje stavke.",
                    "err": "no last offer in session", "trajectory": []}
        say = _ponuda_last_say(rec, note="(citanje zadnje ponude — nista nije mijenjano)")
        log("PONUDA_CHECK_V1: read-only sid=%s items=%d" % (_cur_sid_now(), len(rec.get("items") or [])))
        return {"ok": True, "say": say, "steps": 0, "fastpath": "ponuda_check", "read_only": True,
                "trajectory": [{"tool": "ponuda_last", "args": {"sid": _cur_sid_now()}, "ok": True}]}
    except Exception as _e:
        log("PONUDA_CHECK_V1 greska: %s" % str(_e)[:120])
        return None

