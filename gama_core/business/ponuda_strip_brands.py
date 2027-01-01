"""Extracted from gama_harness (_ponuda_strip_brands) into gama_core.business.ponuda_strip_brands; live harness context resolved at call time."""


def _ponuda_strip_brands(harness, seg):
    """Cut everything from the FIRST brand/model/code. Keep the account if the entire segment is a number (>=5 digits)."""
    h = harness
    _PONUDA_BRAND_TOK = h._PONUDA_BRAND_TOK
    _re = h._re
    try:
        toks = [w.strip(" ,;.:+()[]*\t") for w in str(seg or "").split()]
        toks = [w for w in toks if w]
        if not toks:
            return ""
        if len(toks) == 1 and _re.match(r"^\d{5,}$", toks[0]):
            return toks[0]
        keep = []
        _cut = False
        for w in toks:
            if _PONUDA_BRAND_TOK.match(w) or _re.search(r"\d", w):
                _cut = True
                break
            keep.append(w)
        if not _cut:
            return str(seg or "").strip()
        return " ".join(keep).strip(" ,;.:+")
    except Exception:
        return str(seg or "").strip()

