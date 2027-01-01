"""Extracted from gama_harness (try_fast_research) into gama_core.fastpath.try_fast_research; live harness context resolved at call time."""


def try_fast_research(harness, text):
    """'istrazi/research X' -> full research tool (search->fetch->synthesis with citations). Returns a question or None.
    Blocks internal entity / web-compound / multi-task, empty and placeholder queries -> agent loop."""
    h = harness
    _FASTPATH_STOP_Q = h._FASTPATH_STOP_Q
    _RESEARCH_PREFIX_RE = h._RESEARCH_PREFIX_RE
    _fastpath_blocked = h._fastpath_blocked
    _fastpath_off = h._fastpath_off
    _profile = h._profile
    if _profile() == "general":
        # GAMA research v2 was returning unrelated sources for general topics.
        return None
    if _fastpath_off() or _fastpath_blocked(text):
        return None
    m = _RESEARCH_PREFIX_RE.match(text or "")
    if not m:
        return None
    q = (m.group(1) or "").strip().strip("?.!").strip()
    if len(q) < 4 or q.lower() in _FASTPATH_STOP_Q or q.split()[0].lower() in _FASTPATH_STOP_Q:
        return None
    return q

