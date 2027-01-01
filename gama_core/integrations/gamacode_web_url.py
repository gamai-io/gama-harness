"""Extracted from gama_harness (_gamacode_web_url) into gama_core.integrations.gamacode_web_url; live harness context resolved at call time."""


def _gamacode_web_url(harness):
    """GAMACODE_WEB_URL (env) or public GAMACODE UI; NEVER the old :8443."""
    h = harness
    os = h.os
    try:
        _u = str(os.environ.get("GAMACODE_WEB_URL") or "").strip()
    except Exception:
        _u = ""
    return _u or "http://127.0.0.1:7125/ui"

