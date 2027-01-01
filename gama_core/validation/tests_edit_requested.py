"""Extracted from gama_harness (_tests_edit_requested) into gama_core.validation.tests_edit_requested; live harness context resolved at call time."""


def _tests_edit_requested(harness, text):
    """TEST_EDIT_ALLOWED_V1 (21.12.2026): the user asks to add new tests
    ("dodaj jos 2 testa", "napravi testove") -> editing a test file is NOT tamper."""
    h = harness
    re = h.re
    try:
        t = str(text or "")
        if re.search(r"(?i)\b(?:dodaj\w*|napravi\w*|napi[sš]i\w*|kreiraj\w*|dopuni\w*|ubaci\w*|add|write|create)\b.{0,50}\b(?:test\w*|testov\w*)", t):
            return True
        if re.search(r"(?i)\b(?:jo[sš]\s+)?\d+\s+(?:nova?\s+|automatsk\w*\s+)*test\w*", t):
            return True
        if re.search(r"(?i)\b(?:jos|jo[sš])\s+(?:par\s+|nekoliko\s+)?(?:automatsk\w*\s+)?test\w*", t):
            return True
        return False
    except Exception:
        return False

