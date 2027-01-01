"""Extracted from gama_harness (gama_ponuda_parse_items); live harness context resolved at call time."""


def ponuda_parse_items(harness, raw):
    """PONUDA_ITEMS_V1: all items (sifra:kol, kol x sifra, model 795) — without taking only the first."""
    h = harness
    _ponuda_words = h._ponuda_words
    _re = h._re
    s = _ponuda_words(str(raw or ""))
    out = []
    seen = set()

    def add(code, qty=1, hint="", rabat=None):
        code = str(code or "").upper().strip()
        key = code or ("H:" + str(hint))
        if key in seen:
            return
        seen.add(key)
        try:
            _r = float(str(rabat).replace(",", ".")) if rabat not in (None, "") else 0.0
        except Exception:
            _r = 0.0
        _r = min(100.0, max(0.0, _r))
        out.append({"code": code, "qty": max(1, int(qty or 1)), "hint": str(hint or ""), "rabat": _r})

    if "|" in s or _re.search(r"[A-Za-z0-9_.\-]+\s*:\s*\d+", s):
        for seg in _re.split(r"[|;]", s):
            m = _re.match(r"\s*([A-Za-z0-9_.\-]+)\s*(?::|\s+[xX\u00d7*]\s*|\s+)\s*(\d+(?:[.,]\d+)?)\s*(?::\s*(\d+(?:[.,]\d+)?)\s*%?)?\s*$", seg)
            if m:
                add(m.group(1), int(float(m.group(2).replace(",", "."))), rabat=(m.group(3) if (m.lastindex or 0) >= 3 else None))
        if out:
            return out
    for m in _re.finditer(r"\b([A-Za-z]{0,5}\d[A-Za-z0-9]{1,12})\b\s*(?:x|\u00d7|\*|:)\s*(\d{1,3})\b", s, _re.I):
        add(m.group(1), int(m.group(2)))
    for m in _re.finditer(r"(\d{1,3})\s*(?:kom(?:ada)?|kos|pcs)?\s*(?:[A-Za-z\u00c0-\u017e]{3,}\s+){0,2}\b([A-Za-z]{0,5}\d[A-Za-z0-9]{1,12})\b", s, _re.I):
        add(m.group(2), int(m.group(1)))
    for m in _re.finditer(r"(\d{1,3})\s*[x\u00d7*]\s*\b([A-Za-z]{0,5}\d[A-Za-z0-9]{1,12})\b", s, _re.I):
        add(m.group(2), int(m.group(1)))
    for m in _re.finditer(r"\b([A-Za-z]{0,5}\d[A-Za-z0-9]{1,12})\b\s*[,;]?\s*(\d{1,3})\s*(?:kom(?:ada)?|kom\.?|kos|pcs)\b", s, _re.I):
        add(m.group(1), int(m.group(2)))
    for m in _re.finditer(r"\b([A-Za-z]{0,5}\d[A-Za-z0-9]{1,12})\b", s):
        _c = m.group(1)
        # PONUDA_CODE_SHORT_NUM_SKIP_V1: "795" is a model (hint), not a code; skip short purely-numeric ones.
        if _re.search(r"[A-Za-z]", _c) or len(_c) >= 5:
            add(_c, 1)
    for m in _re.finditer(r"\b(sifra|sifru|\u0161ifra|\u0161ifru|artikal|artikla)\s*:?\s*(\d{4,8})\b", s, _re.I):
        add(m.group(2), 1)
    for m in _re.finditer(r"\b(ultra\s*max|ultramax|ultra|magnum|reactor|titan|graco|gx)\s*[-\s]*(\d{2,4}[a-z]?)\b", s, _re.I):
        add("", 1, (m.group(1) + " " + m.group(2)).upper())
    return out


