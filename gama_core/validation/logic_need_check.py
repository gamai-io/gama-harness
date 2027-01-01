"""Extracted from gama_harness (_logic_need_check) into gama_core.validation.logic_need_check; live harness context resolved at call time."""


def _logic_need_check(harness, text, say):
    """LOGIC_SELFCHECK_V1: short logic task with a one-line answer -> check conditions before final."""
    h = harness
    _folda = h._folda
    _re = h._re
    try:
        t = _folda(str(text or "").lower())
        _s = str(say or "").strip()
        if len(t) > 620 or len(_s) > 520 or "```" in _s or "\n" in _s:
            return False
        if _re.search(r"(uporedi|usporedi|poredi|razlik\w*|compare|versus)", t):
            return False
        if not _re.search(r"(jednom linijom|jedna linija|samo imena|bez objasnjenja|tacan redoslijed|redoslijed|pored|slijeva|zdesna)", t):
            return False
        if not _re.search(r"\b(?:sjede|stoje|red|susjed|odmah|prvi|prva|zadnji|posljednji|nije|nisu|ako|svaki|svi)\b", t):
            return False
        return True
    except Exception:
        return False

