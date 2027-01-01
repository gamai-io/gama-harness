"""Extracted from gama_harness (_ponuda_terms) into gama_core.business.ponuda_terms; live harness context resolved at call time."""


def _ponuda_terms(harness, text):
    """PONUDA_TERMS_V1 (2026-10-21, T2_b2b #3): delivery deadline and payment ONLY from the user's text.
    The generator has default '10 radnih dana' / '30 dana' — that is a made-up deadline, so we send 'po dogovoru'."""
    h = harness
    _folda = h._folda
    _re = h._re
    t = _folda(str(text or "").lower())
    _plac = ""
    _ispor = ""
    _m = _re.search(r"(?:rok\s*(?:isporuke|dostave)|isporuk\w*|dostav\w*)(?:(?!placanj|avans|gotovin|pouzece|na\s+rate|kredit)[^\d,;]){0,20}(\d{1,3}(?:\s*[-\u2013]\s*\d{1,3})?)\s*(radnih\s*)?(dana|dan|sedmic\w*|tjed\w*)", t)
    if _m:
        _ispor = ("%s %s%s" % (_m.group(1).replace(" ", ""), _m.group(2) or "", _m.group(3))).strip()
    elif _re.search(r"(?:isporuk\w*|dostav\w*|rok\s*(?:isporuke|dostave))", t) and _re.search(r"\b(odmah|isti dan|danas|na stanju)\b", t):
        _ispor = "na stanju" if _re.search(r"\bna stanju\b", t) else "odmah"
    elif not _re.search(r"placanj", t) and _re.search(r"\b\d{1,3}\s*(?:radnih\s*dana|sedmic\w*|tjed\w*)", t):
        _ispor = _re.search(r"\b\d{1,3}\s*(?:radnih\s*dana|sedmic\w*|tjed\w*)", t).group(0).strip()
    _m2 = _re.search(r"(?:rok\s*)?placanj\w*(?:(?!isporuk|dostav)[^\d,;]){0,16}(\d{1,3})\s*dana", t)
    if _m2: _plac = "%s dana" % _m2.group(1)
    elif (_ma := _re.search(r"\bavans\b\D{0,8}?(\d{1,3})\s*%", t)): _plac = "avans %s%%" % _ma.group(1)
    elif "avans" in t: _plac = "avans"
    elif (_ms := _re.search(r"\b(pouzecem|na\s+rate|kredit|gotovin\w*|kes)\b", t)): _plac = _ms.group(1)
    return (_plac or "po dogovoru", _ispor or "po dogovoru")

