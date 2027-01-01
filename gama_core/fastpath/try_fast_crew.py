"""Extracted from gama_harness (try_fast_crew) into gama_core.fastpath.try_fast_crew; live harness context resolved at call time."""


def try_fast_crew(harness, text):
    """'eksperti/strucnjaci/crew X' -> tool_crew (persona in parallel). Returns a goal or None. Meta-commands NO."""
    h = harness
    _CREW_META_RE = h._CREW_META_RE
    _CREW_RE = h._CREW_RE
    _CREW_STRIP_RE = h._CREW_STRIP_RE
    _FASTPATH_STOP_Q = h._FASTPATH_STOP_Q
    _fastpath_blocked = h._fastpath_blocked
    _fastpath_off = h._fastpath_off
    _folda = h._folda
    if _fastpath_off() or _fastpath_blocked(text, internal=False):  # crew = LOKALNA persona, interni entitet OK
        return None
    if not _CREW_RE.search(text or ""):
        return None
    if _CREW_META_RE.search(_folda(str(text or "").lower())):
        return None
    g = _CREW_STRIP_RE.sub("", str(text or "")).strip().strip("?.!").strip()
    if len(g) < 4 or g.lower() in _FASTPATH_STOP_Q or g.split()[0].lower() in _FASTPATH_STOP_Q:
        return None
    return g

