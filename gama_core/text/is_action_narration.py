"""Extracted from gama_harness (_is_action_narration) into gama_core.text.is_action_narration; live harness context resolved at call time."""


def _is_action_narration(harness, say):
    """ACTION_NARRATION_V2: model says it is executing now but emitted no tool call."""
    h = harness
    _re = h._re
    try:
        s = str(say or "").strip()
        if not s or len(s) > 320:
            return False
        if _re.search(r"(?i)\b(?:evo\s+odgovor|odgovor\s+je|rezultat\s+je|na\s+primjer|na\s+primer|"
                      r"ne,\s+ovo\s+je|ovo\s+je\s+(?:tekst|pismo|odgovor|poruka))\b", s):
            return False
        _verb = r"(?:izvr[sš]avam|pokre[cć]em|[sš]aljem|provjeravam|radim|vr[sš]im|nastavljam)"
        return bool(
            _re.search(r"(?i)(?:^|\b)(?:sada|sad|odmah)\s+(?:stvarno\s+|ih\s+|ga\s+|to\s+)?" + _verb + r"\b", s)
            or _re.search(r"(?i)^\s*" + _verb + r"\b[^.\n]{0,120}[.!?]?:?\s*$", s)
            or _re.search(r"(?i)\b" + _verb + r"\b[^.\n]{0,60}\b(?:sada|sad)\b", s)
            or _re.search(r"(?i)\b(?:pokre[cć]em|izvr[sš]avam|[sš]aljem)\b[^.\n]{0,80}"
                          r"\b(?:paralelno|komand[aeu]|prompt|upit|zahtjev|alat[ae]?)\b", s)
            or _re.search(r"(?i)\b(?:sada|sad)\s+(?:[cć]u)\s+(?:pozvat[i]?|pokrenut[i]?|poslat[i]?|"
                          r"izvr[sš]it[i]?|provjerit[i]?|uradit[i]?)\b", s))
    except Exception:
        return False

