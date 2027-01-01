"""Extracted from gama_harness (_nt6_dt_parse_ics) into gama_core.tools.nt6_dt_parse_ics; live harness context resolved at call time."""


def _nt6_dt_parse_ics(harness, s):
    h = harness
    from datetime import datetime
    _v = str(s or "").strip()
    for _f in ("%Y%m%dT%H%M%SZ", "%Y%m%dT%H%M%S", "%Y%m%d"):
        try:
            return datetime.strptime(_v, _f)
        except Exception:
            continue
    return None

