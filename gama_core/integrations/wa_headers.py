"""Extracted from gama_harness (_wa_headers) into gama_core.integrations.wa_headers; live harness context resolved at call time."""


def _wa_headers(harness):
    h = harness
    CONFIG = h.CONFIG
    os = h.os
    _wk = str(CONFIG.get("waha_key") or os.environ.get("WAHA_API_KEY") or "")
    _h = {"Content-Type": "application/json"}
    if _wk:
        _h["X-Api-Key"] = _wk
    return _h

