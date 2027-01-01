"""Extracted from gama_harness (_ponuda_hist_key) into gama_core.business.ponuda_hist_key; live harness context resolved at call time."""


def _ponuda_hist_key(harness, rec):
    h = harness
    _n = str(rec.get("num") or "").strip()
    if _n:
        return ("num", _n)
    _s = str(rec.get("sha256") or rec.get("pdf") or "").strip()
    if _s:
        return ("sha", _s)
    return ("ts", str(rec.get("ts") or ""))

