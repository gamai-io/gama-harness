"""Extracted from gama_harness (_glossary_for) into gama_core.business.glossary_for; live harness context resolved at call time."""


def _glossary_for(harness, text):
    h = harness
    _TERM_GLOSSARY = h._TERM_GLOSSARY
    try:
        t = str(text or "").lower()
        _hits = [v for k, v in _TERM_GLOSSARY.items() if k in t]
        return ("\nKONTEKST POJMOVA:\n" + "\n".join(_hits)) if _hits else ""
    except Exception:
        return ""

