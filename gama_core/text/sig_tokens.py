"""Extracted from gama_harness (_sig_tokens) into gama_core.text.sig_tokens; live harness context resolved at call time."""


def _sig_tokens(harness, s):
    h = harness
    _CLAIM_STOP = h._CLAIM_STOP
    _folda = h._folda
    _re = h._re
    try:
        return [w for w in _re.findall(r"[A-Za-z0-9\u00c0-\u024f]{4,}", _folda(str(s or "").lower()))
                if w not in _CLAIM_STOP]
    except Exception:
        return []

