"""Extracted from gama_harness (_hist_user_text) into gama_core.sessions.hist_user_text; live harness context resolved at call time."""


def _hist_user_text(harness, t):
    """HIST_NO_RESUME_BLOCK_V1: ONLY the user's text goes into history, without injected state."""
    h = harness
    _t = str(t or "")
    _mark = "\n\nNOVI ZAHTJEV: "
    if _t.lstrip().startswith("STANJE IZ PRETHODNOG TOKA") and _mark in _t:
        return _t.split(_mark, 1)[1]
    if _t.lstrip().startswith("NASTAVAK ISTOG ZADATKA"):
        if "KORISNIK SADA: " in _t:
            return _t.rsplit("KORISNIK SADA: ", 1)[1]
        if _mark in _t:
            return _t.split(_mark, 1)[1]
    return _t

