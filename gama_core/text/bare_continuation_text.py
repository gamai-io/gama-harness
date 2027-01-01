"""Extracted from gama_harness (_bare_continuation_text) into gama_core.text.bare_continuation_text; live harness context resolved at call time."""


def _bare_continuation_text(harness, text):
    """TASK_RESUME_BARE_V1: only a short resume command ('nastavi'; 'hajde' is
    handled separately) may enter the task_done shortcircuit. 'nastavi <new request>'
    is a NEW query (e.g. 'nastavi kakav je to nepotpun odgovor koristi gama brain')."""
    h = harness
    _re = h._re
    try:
        return bool(_re.match(
            r"(?i)^\s*(?:nastavi|continue|dovrsi|dovr[s\u0161]i|gde\s+si\s+stao|gdje\s+si\s+stao)"
            r"(?:\s+od\b[^.!?]{0,40})?\s*(?:molim)?\s*[.!?]*\s*$",
            str(text or "").strip()))
    except Exception:
        return False

