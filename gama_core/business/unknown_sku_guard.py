"""Extracted from gama_harness (_unknown_sku_guard) into gama_core.business.unknown_sku_guard; live harness context resolved at call time."""


def _unknown_sku_guard(harness, say, text):
    """UNKNOWN_SKU_GUARD_V1: if the item does not exist, leave no price at all in the answer."""
    h = harness
    _re = h._re
    try:
        s = str(say or "")
        t = str(text or "")
        if not _re.search(r"(koliko|cijen|kosta|ko\u0161ta|price)", t, _re.I):
            return s
        if not _re.search(r"(?i)(artikl|artikal|proizvod|sku|katalog|ponud)", t):
            return s
        if _re.search(r"(?i)(fajl|file|putanj|/tmp/|/opt/|workspace/|\.py\b)", t + " " + s):
            return s
        if not _re.search(r"(nema\s+artikl|ne\s+postoji|0\s+redova|nije\s+(nadjen|na\u0111en|prona)|nepoznat)", s, _re.I):
            return s
        return _re.sub(r"\d[\d\.,]*\s*(?:KM|BAM|km|bam)\b", "[bez cijene]", s)
    except Exception:
        return say

