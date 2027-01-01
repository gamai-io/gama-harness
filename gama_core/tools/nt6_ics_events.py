"""Extracted from gama_harness (_nt6_ics_events) into gama_core.tools.nt6_ics_events; live harness context resolved at call time."""


def _nt6_ics_events(harness):
    h = harness
    _NT6_CAL = h._NT6_CAL
    _nt6_ics_parse = h._nt6_ics_parse
    try:
        with open(_NT6_CAL, "r", encoding="utf-8") as _f:
            return _nt6_ics_parse(_f.read())
    except Exception:
        return []

