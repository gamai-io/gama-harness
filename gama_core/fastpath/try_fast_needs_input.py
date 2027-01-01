"""Extracted from gama_harness (try_fast_needs_input) into gama_core.fastpath.try_fast_needs_input; live harness context resolved at call time."""


def try_fast_needs_input(harness, text):
    """NEEDS_INPUT_V1 (2026-11-27): an incomplete request asks instead of creating an empty file/PDF.

    "write file /tmp/x.txt" (without content) created an empty file; "make pdf" created
    a PDF with placeholder text. Both waste time and leave garbage.
    """
    h = harness
    _re = h._re
    try:
        t = str(text or "").strip()
        if not (6 <= len(t) <= 120):
            return None
        m1 = _re.match(r"(?i)^\s*(?:napisi|napi\u0161i|napravi|upisi|upi\u0161i|kreiraj|spremi)\s+"
                       r"(?:mi\s+)?(?:fajl|file|datoteku)\s+(\S+)\s*[.!]?\s*$", t)
        if m1:
            return {"ok": True, "engine": "clarify", "steps": 0, "shortcircuit": "needs_content",
                    "say": "What should be written to file `%s`? Provide the content (e.g., \"write file %s with text HELLO\")."
                           % (m1.group(1), m1.group(1)), "trajectory": []}
        m2 = _re.match(r"(?i)^\s*(?:napravi|napi\u0161i|napisi|sastavi|pripremi|generisi|generi\u0161i)\s+"
                       r"(?:mi\s+)?(?:pdf|docx|word|dokument|izvje[s\u0161]taj|izvestaj|report)\s*[.!]?\s*$", t)
        if m2:
            return {"ok": True, "engine": "clarify", "steps": 0, "shortcircuit": "needs_topic",
                    "say": "What should the document be about? Provide the topic (e.g., \"create a PDF report on sleep hygiene\").",
                    "trajectory": []}
    except Exception:
        pass
    return None

