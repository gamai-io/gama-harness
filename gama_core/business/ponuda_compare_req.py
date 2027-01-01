"""Extracted from gama_harness (_ponuda_compare_req) into gama_core.business.ponuda_compare_req; live harness context resolved at call time."""


def _ponuda_compare_req(harness, text):
    h = harness
    _folda = h._folda
    _re = h._re
    try:
        t = _folda(str(text or "").lower())
        if not _re.search(r"\b(uporedi|uporedite|poredi|poredite|usporedi|usporedite|razlik\w*|razlika)\b", t):
            return False
        return bool(_re.search(r"\b(ponud\w*|predracun\w*)\b", t)
                    or _re.search(r"\b(zadnj\w*|posljednj\w*|prethodn\w*|pretprosl\w*|dvije)\b", t))
    except Exception:
        return False

