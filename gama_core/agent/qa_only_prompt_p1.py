"""Extracted from gama_harness (_qa_only_prompt_p1) into gama_core.agent.qa_only_prompt_p1; live harness context resolved at call time."""


def _qa_only_prompt_p1(harness, text):
    """Q&A-only prompt detector: true for explain/answer prompts, false when an edit verb targets a code artifact."""
    h = harness
    _re = h._re
    try:
        _t = str(text or "")
        _qa_verbs = bool(_re.search(r"(?i)\b(dokaži|dokazi|objasni|izračunaj|izracunaj|uporedi|analiziraj|definiši|definisi|sumiraj|odgovori|pitanje)\b", _t))
        _edit_strong = r"\b(?:popravi|ispravi|fix|izmijeni|refaktor\w*|implementiraj|kreiraj|napiši|napisi|napravi|ažuriraj|azuriraj|add|create|update|write|change)\b"
        _edit_dodaj = r"\bdodaj\b"
        _edit_target = r"\b(?:fajl|file|kod|code|funkc\w*|endpoint|repo|skript\w*|test\w*|app|bug|gre[sš]k\w*|issue|\.py|\.js|\.ts|\.go|\.rs|\.java|\.cs|\.php|\.rb)\b"
        _strong = bool(_re.search(_edit_strong, _t, _re.I))
        _dodaj_target = bool(_re.search(_edit_dodaj + r".{0,90}" + _edit_target, _t, _re.I)
                             or _re.search(_edit_target + r".{0,60}" + _edit_dodaj, _t, _re.I))
        # "dodaj svoju provjeru" is not a code edit; "dodaj endpoint u app.py" is
        return bool(_qa_verbs and not _strong and not _dodaj_target)
    except Exception:
        return False

