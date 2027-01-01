"""Extracted from gama_harness (_last_cust_set) into gama_core.business.last_cust_set; live harness context resolved at call time."""


def _last_cust_set(harness, sid, cust):
    h = harness
    _LAST_CUST = h._LAST_CUST
    try:
        _s = str(sid or "")
        if _s and isinstance(cust, dict) and cust.get("konto"):
            _LAST_CUST[_s] = dict(cust)
    except Exception:
        pass

