"""Extracted from gama_harness (_ponuda_customer_phrases) into gama_core.business.ponuda_customer_phrases; live harness context resolved at call time."""


def _ponuda_customer_phrases(harness, raw):
    h = harness
    _PONUDA_BRAND_TOK = h._PONUDA_BRAND_TOK
    _PONUDA_STOP = h._PONUDA_STOP
    _folda = h._folda
    _ponuda_norm = h._ponuda_norm
    _ponuda_strip_brands = h._ponuda_strip_brands
    _re = h._re
    t = str(raw or "")
    out = []
    m = _re.search(r"kup(?:ac|cu|ca)\s*[:\-]?\s*(.+)$", t, _re.I)
    if m:
        seg = _re.split(r"[;,.]|\s+i\s+", m.group(1), maxsplit=1)[0].strip()
        seg = _ponuda_strip_brands(seg)
        seg = _re.sub(r"^kup(?:ac|aca|cu|ca)\s+", "", seg, flags=_re.I)
        if seg:
            out.append(seg)
    if not out:
        m = _re.search(r"\bza\s+(.+)$", t, _re.I)
        if m:
            # FIXCUST_V1 (2026-10-21): even without a separator ("za ACME Graco 795 + 2x XHD211") strip brand/model
            seg = _re.split(r"[;,.:+]|\s+[x\u00d7]\s+|\s+i\s+", m.group(1), maxsplit=1)[0].strip()
            seg = _ponuda_strip_brands(seg)
            if seg:
                out.append(seg)
    if not out and t and not _re.search(r"\d", t) and len(t) <= 60:
        _seg = _ponuda_strip_brands(t.strip())
        if _seg:
            out.append(_seg)
    if not out:
        words = _re.findall(r"[A-Za-z\u00c0-\u017e0-9.\-]{3,}", t)
        out = [w for w in words
               if _folda(w.lower()) not in _PONUDA_STOP and not _PONUDA_BRAND_TOK.match(w)][:6]
    seen = set()
    res = []
    for x in out:
        x = _ponuda_norm(x)
        if x and x.lower() not in seen:
            seen.add(x.lower())
            res.append(x)
    return res

