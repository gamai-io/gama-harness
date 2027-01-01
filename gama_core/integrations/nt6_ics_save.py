"""Extracted from gama_harness (_nt6_ics_save) into gama_core.integrations.nt6_ics_save; live harness context resolved at call time."""


def _nt6_ics_save(harness, evs):
    h = harness
    _NT6_CAL = h._NT6_CAL
    _nt6_write_text = h._nt6_write_text
    _L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//GAMA Harness//Native Calendar//BS", "CALSCALE:GREGORIAN"]
    for _e in evs:
        _L.append("BEGIN:VEVENT")
        _L.append("UID:%s" % _e.get("UID", ""))
        _L.append("DTSTAMP:%s" % _e.get("DTSTAMP", ""))
        _L.append("DTSTART:%s" % _e.get("DTSTART", ""))
        _L.append("DTEND:%s" % _e.get("DTEND", ""))
        _L.append("SUMMARY:%s" % _e.get("SUMMARY", ""))
        if _e.get("DESCRIPTION"):
            _L.append("DESCRIPTION:%s" % _e.get("DESCRIPTION", ""))
        _L.append("END:VEVENT")
    _L.append("END:VCALENDAR")
    return _nt6_write_text(_NT6_CAL, "\r\n".join(_L) + "\r\n")

