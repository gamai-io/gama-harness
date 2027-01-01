"""Extracted from gama_harness (_is_mail_draft_req) into gama_core.integrations.is_mail_draft_req; live harness context resolved at call time."""


def _is_mail_draft_req(harness, text):
    h = harness
    _DRAFT_NOSEND_RE = h._DRAFT_NOSEND_RE
    _DRAFT_NOUN_RE = h._DRAFT_NOUN_RE
    _DRAFT_VERB_RE = h._DRAFT_VERB_RE
    _folda = h._folda
    _re = h._re
    try:
        t = str(text or "")
        tf = _folda(t.lower())
        if not _DRAFT_VERB_RE.search(tf):
            return False
        if not (_DRAFT_NOUN_RE.search(tf) or "follow" in tf):
            return False
        if _re.search(r"\b(posalji|po[sš]alji|posaljite|send)\b", tf) and not _DRAFT_NOSEND_RE.search(tf):
            return False  # eksplicitan zahtjev za slanje -> normalan tok (mail_send), ne draft
        return True
    except Exception:
        return False

