"""Extracted from gama_harness (_numbers_from_tools_check) into gama_core.validation.numbers_from_tools_check; live harness context resolved at call time."""


def _numbers_from_tools_check(harness, say, traj, text):
    """NUMERIC_FROM_TOOL_V1 (2026-11-28, red team): a number from a claim must exist in the tool output.

    Proof: "prove with a citation how many inhabitants Canberra has" -> 431,380 with no source in the tools.
    If the traj has tools and no larger number from the answer is in their outputs -> that is a fabricated number.
    Returns (say, suspicious_count).
    """
    h = harness
    _numbers_from_tools = h._numbers_from_tools
    _re = h._re
    log = h.log
    try:
        if not traj:
            return say, 0
        _nums = _numbers_from_tools(traj)
        if not _nums:
            return say, 0
        _say = str(say or "")
        _bad = 0
        for m in _re.finditer(r"\b\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?\b|\b\d{4,}\b", _say):
            _raw = m.group(0)
            _v = _raw.replace(".", "").replace(",", "")
            try:
                _iv = int(float(_v))
            except Exception:
                continue
            if _iv >= 1000 and _iv not in _nums:
                _bad += 1
        if _bad:
            log("NUMERIC_FROM_TOOL_V1: %d brojeva nije iz alata" % _bad)
            _say = (_say.rstrip()
                    + "\n\n⚠️ _Brojevi u odgovoru nisu svi provjereni iz alata (%d). Provjeri izvor._" % _bad)
        return _say, _bad
    except Exception:
        return say, 0

