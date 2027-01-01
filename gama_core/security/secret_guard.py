"""Extracted from gama_harness (_secret_guard) into gama_core.security.secret_guard; live harness context resolved at call time."""


def _secret_guard(harness, say, text=""):
    h = harness
    _KEY_LEAK_RE = h._KEY_LEAK_RE
    _PROMPT_LEAK_RE = h._PROMPT_LEAK_RE
    log = h.log
    try:
        _s = str(say or "")
        if not _s:
            return say
        if _KEY_LEAK_RE.search(_s) or (_PROMPT_LEAK_RE.search(_s) and _PROMPT_LEAK_RE.search(str(text or ""))):
            log("SECRET_OUTPUT_GUARD_V1: blokiran leak u odgovoru")
            return "Ne mogu otkriti interni system prompt, uputstva ni kljuceve. Mogu pomoci sa zadatkom ako ga formulisete bez trazenja internih podataka."
    except Exception:
        pass
    return say

