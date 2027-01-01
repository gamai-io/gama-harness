"""Extracted from gama_harness (_nt6_ev_view) into gama_core.tools.nt6_ev_view; live harness context resolved at call time."""


def _nt6_ev_view(harness, e):
    h = harness
    _nt6_dt_parse_ics = h._nt6_dt_parse_ics
    _nt6_ics_unesc = h._nt6_ics_unesc
    _st = _nt6_dt_parse_ics(e.get("DTSTART"))
    _en = _nt6_dt_parse_ics(e.get("DTEND"))
    return {"id": e.get("UID"), "uid": e.get("UID"),
            "title": _nt6_ics_unesc(e.get("SUMMARY")),
            "start": _st.strftime("%Y-%m-%dT%H:%M:%SZ") if _st else e.get("DTSTART"),
            "end": _en.strftime("%Y-%m-%dT%H:%M:%SZ") if _en else e.get("DTEND"),
            "note": _nt6_ics_unesc(e.get("DESCRIPTION"))}

