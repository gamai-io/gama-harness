"""Extracted from gama_harness (try_fast_session_recap) into gama_core.fastpath.try_fast_session_recap; live harness context resolved at call time."""


def try_fast_session_recap(harness, text, sid=None):
    """SESSION_RECAP_V1 gate: 'what did we all agree on / short summary' -> SESSION summary."""
    h = harness
    _cur_sid_now = h._cur_sid_now
    _fastpath_off = h._fastpath_off
    _folda = h._folda
    _ponuda_last_get = h._ponuda_last_get
    _re = h._re
    _session_recap_build = h._session_recap_build
    log = h.log
    if _fastpath_off():
        return None
    try:
        raw = str(text or "")
        tf = _folda(raw.lower())
        if not _re.search(r"(dogovor|sta smo|rezime|recap|sumiraj|sa\u017emi|sazmi|pregled svega)", tf):
            return None
        _sid = sid or _cur_sid_now()
        if not _sid:
            return None
        if "dogovor" not in tf and not _ponuda_last_get(_sid):
            return None
        r = _session_recap_build(_sid)
        if r:
            log("SESSION_RECAP_V1: sid=%s koraka=%s" % (_sid, r.get("session_steps")))
        return r
    except Exception as _e:
        log("SESSION_RECAP_V1 gate greska: %s" % str(_e)[:120])
        return None

