"""Extracted from gama_harness (_ponuda_drop_req) into gama_core.business.ponuda_drop_req; live harness context resolved at call time."""


def _ponuda_drop_req(harness, text):
    h = harness
    _folda = h._folda
    _re = h._re
    try:
        t = _folda(str(text or "").lower())
        t = _re.sub(r"\bbez\s+(izmjena|izmena|promjena|promena|greske|gre[sš]ke|razlike)\b", " ", t)
        if not _re.search(r"\b(bez|ukloni(?:te)?|izbaci(?:te)?|izostavi(?:te)?|skini|makni)\b", t):
            return False
        _has_ponuda = bool(_re.search(r"\b(ponud\w*|predracun\w*)\b", t))
        if _has_ponuda and _re.search(r"\b(bez|ukloni(?:te)?|izbaci(?:te)?|izostavi(?:te)?|skini|makni)\b", t):
            return True
        if _re.search(r"\b(ukloni(?:te)?|izbaci(?:te)?|izostavi(?:te)?|skini|makni)\b", t) and _re.search(r"\b(isto|istu|ista|istog|istom|zadnj\w*|gornj\w*|prethodn\w*|t[au])\b", t):
            return True
        return bool(_re.search(r"\b(ukloni(?:te)?|izbaci(?:te)?|izostavi(?:te)?)\b", t) and _re.search(r"[0-9a-z][0-9a-z\-\./]{3,}", t))
    except Exception:
        return False

