"""Extracted from gama_harness (try_fast_price_change_ask) into gama_core.fastpath.try_fast_price_change_ask; live harness context resolved at call time."""


def try_fast_price_change_ask(harness, text):
    h = harness
    _fastpath_off = h._fastpath_off
    _re = h._re
    if _fastpath_off():
        return None
    try:
        _tl = str(text or "").lower()
        if _re.search(r"(promijeni|promeni|izmijeni|postavi|stavi|prebaci)\s+.*cijen", _tl) and not _re.search(r"\b[A-Za-z]{1,6}\d[\w./-]{1,14}\b", str(text or "")):
            return {"ok": True, "say": "Which item or quote should I change the price for? Provide the code (e.g. XHD211) or quote number — I won't change the price blindly.", "steps": 1, "fastpath": "price-change-ask", "trajectory": []}
    except Exception:
        pass
    return None

