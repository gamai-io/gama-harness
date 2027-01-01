"""Extracted from gama_harness (_sysinfo_query) into gama_core.tools.sysinfo_query; live harness context resolved at call time."""


def _sysinfo_query(harness, text):
    """SYSINFO_FASTPATH_V1: 'check disk/ram/cpu/uptime' -> deterministic response, no LLM."""
    h = harness
    _SYSINFO_EXCL_RE = h._SYSINFO_EXCL_RE
    _SYSINFO_VERB_RE = h._SYSINFO_VERB_RE
    _folda = h._folda
    _sysinfo_kinds = h._sysinfo_kinds
    node_hits = h.node_hits
    try:
        raw = str(text or "")
        t = _folda(raw.lower())
        if not t.strip() or _SYSINFO_EXCL_RE.search(t):
            return False
        try:
            if node_hits(raw):  # "RAM na serveru" -> inventory cvor, ne lokalni sysinfo
                return False
        except Exception:
            pass
        kinds = _sysinfo_kinds(t)
        if not kinds:
            return False
        if _SYSINFO_VERB_RE.search(t):
            return True
        # kratki upiti tipa "disk", "ram", "cpu", "uptime"
        return len(t.split()) <= 3
    except Exception:
        return False

