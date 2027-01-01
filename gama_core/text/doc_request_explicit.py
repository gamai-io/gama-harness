"""Extracted from gama_harness (_doc_request_explicit) into gama_core.text.doc_request_explicit; live harness context resolved at call time."""


def _doc_request_explicit(harness, text):
    """DOC_GATE_V1: explicit request for a document (docx/pdf/word/'write a document'/'in a document')."""
    h = harness
    _DOC_EXPLICIT_RE = h._DOC_EXPLICIT_RE
    _DOC_MAKE_RE = h._DOC_MAKE_RE
    _folda = h._folda
    _re = h._re
    try:
        t = _folda(str(text or "").lower())
        if not t.strip():
            return False
        if _DOC_EXPLICIT_RE.search(t):
            return True
        if _DOC_MAKE_RE.search(t):
            return True
        if _re.search(r"\b(tabelu|tabeli|tabelom|tabela|tablicu|izvje[sš]taj|izvjestaj|brief|poster|letak|sa[zž]etak|plan\s+(ka[mn]panje|[cč]asa|putovanja|rada|projekta))\b", t):
            return True
        return False
    except Exception:
        return False

