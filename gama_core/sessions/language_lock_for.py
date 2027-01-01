"""Extracted from gama_harness (_language_lock_for) into gama_core.sessions.language_lock_for; live harness context resolved at call time."""


def _language_lock_for(harness, text=None, sid=None):
    h = harness
    _lang_of_text = h._lang_of_text
    try:
        import gama_lang as _GLk
        return _GLk.lock(_lang_of_text(text, sid=sid))
    except Exception:
        return ""

