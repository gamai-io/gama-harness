"""Extracted from gama_harness (_mail_draft_validate) into gama_core.integrations.mail_draft_validate; live harness context resolved at call time."""


def _mail_draft_validate(harness, body, cust, rec):
    """LLM text passes ONLY if it has no fabricated numbers/promises and has the correct customer.
    Returns (ok, reason) so the log shows why it fell back."""
    h = harness
    _DRAFT_BAD_RE = h._DRAFT_BAD_RE
    _DRAFT_CLAIM_RE = h._DRAFT_CLAIM_RE
    _DRAFT_DAYS_RE = h._DRAFT_DAYS_RE
    _DRAFT_MONEY_RE = h._DRAFT_MONEY_RE
    _folda = h._folda
    re = h.re
    try:
        b = str(body or "").strip()
        if len(b) < 80 or len(b) > 1400:
            return (False, "duzina")
        if _DRAFT_BAD_RE.search(b):
            return (False, "verifikacijski-kod")
        if _DRAFT_MONEY_RE.search(b):
            return (False, "izmislena-cijena")
        if _DRAFT_CLAIM_RE.search(b):
            return (False, "lazna-tvrdnja-prilog/slanje")
        if _DRAFT_DAYS_RE.search(b):
            return (False, "izmislen-rok")
        name = str((cust or {}).get("naziv") or "").strip()
        if name:
            tok = _folda(re.split(r"\s+", name)[0].upper())
            if tok and tok not in _folda(b.upper()):
                return (False, "nema-kupca")
        if "GAMA" not in b.upper():
            return (False, "nema-potpisa")
        return (True, "")
    except Exception as _ve:
        return (False, "exc:%s" % str(_ve)[:60])

