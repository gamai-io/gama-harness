"""Extracted from gama_harness (_claim_literal_evidence) into gama_core.validation.claim_literal_evidence; live harness context resolved at call time."""


def _claim_literal_evidence(harness, sentence, doc_lower):
    h = harness
    _CLAIM_URL_RE = h._CLAIM_URL_RE
    _re = h._re
    s = str(sentence or "")
    dc = str(doc_lower or "")
    if not s or not dc:
        return False
    for n in _re.findall(r"\d{3,}", s):
        if n in dc:
            return True
    for u in _CLAIM_URL_RE.findall(s):
        u = u.strip().rstrip(".,;:!?)\u201d\"").lower()
        if not u:
            continue
        if u in dc:
            return True
        host = _re.sub(r"^(?:https?://)?(?:www\.)?", "", u).split("/")[0]
        if len(host) >= 4 and host in dc:
            return True
    return False

