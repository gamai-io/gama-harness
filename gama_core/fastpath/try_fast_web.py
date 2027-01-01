"""Extracted from gama_harness (try_fast_web) into gama_core.fastpath.try_fast_web; live harness context resolved at call time."""


def try_fast_web(harness, text):
    h = harness
    _WEB_RE = h._WEB_RE
    _fastpath_off = h._fastpath_off
    _folda = h._folda
    if _fastpath_off():
        return None
    """WEB_FASTPATH_V1: 'pretrazi web/googleaj/nadji na internetu ...' -> web_search + kratak sazetak."""
    _tw = _folda(str(text or "").lower())
    if any(w in _tw for w in ("napravi","naprav","kreiraj","posalji","poslaji","pošalji","mail","mejl","excel","xlsx","word","pdf","docx","uporedi","u bazu","uporedb","izvjest","tabel","analiziraj","procitaj","pročitaj","notion")):
        return None  # WEB_COMPOUND_GUARD_V1: visenamjenski zadatak -> agent loop
    m = _WEB_RE.match(text or "")
    if not m:
        return None
    q = (m.group(1) or "").strip().strip('?.')
    return q or None

