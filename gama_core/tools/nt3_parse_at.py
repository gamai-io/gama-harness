"""Extracted from gama_harness (_nt3_parse_at) into gama_core.tools.nt3_parse_at; live harness context resolved at call time."""


def _nt3_parse_at(harness, v):
    """NATIVE_TOOLS_3_V1: ISO ('2026-10-21T10:00:00', '...Z', with space) -> unix ts or None."""
    h = harness
    time = h.time
    _s = str(v or "").strip()
    if not _s:
        return None
    _s2 = _s.replace("Z", "").replace("+00:00", "")
    for _fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return time.mktime(time.strptime(_s2[:19], _fmt))
        except Exception:
            continue
    return None

