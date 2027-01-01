"""Extracted from gama_harness (_ponuda_context_req) into gama_core.business.ponuda_context_req; live harness context resolved at call time."""


def _ponuda_context_req(harness, text):
    """PONUDA_CTX_REQ_V1: 'za to' / 'tu' / 'istu ponudu' = continue from the last offer in the session."""
    h = harness
    _folda = h._folda
    _re = h._re
    try:
        t = _folda(str(text or "").lower())
        return bool(_re.search(r"\b(za\s+to|na\s+to|tu\s+ponudu|ovu\s+ponudu|istu\s+ponudu|ista\s+ponuda|"
                               r"tu|ovu|istu|istog|istom|naveden\w*|gore)\b", t))
    except Exception:
        return False

