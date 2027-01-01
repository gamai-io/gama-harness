"""Extracted from gama_harness (_sc_try_time_date) into gama_core.sessions.sc_try_time_date; live harness context resolved at call time."""


def _sc_try_time_date(harness, text):
    h = harness
    _re = h._re
    _sc_hit = h._sc_hit
    _sc_is_time_date = h._sc_is_time_date
    time = h.time
    _t = str(text or "").strip()
    if not _sc_is_time_date(_t):
        return None
    _now = time.localtime()
    try:
        _tz = time.strftime("%Z", _now)
    except Exception:
        _tz = ""
    _en = bool(_re.search(r"(?i)^\s*(?:what|which|current|date|time|today)", _t))
    _wdb = ("ponedjeljak", "utorak", "srijeda", "četvrtak", "petak", "subota", "nedjelja")[_now.tm_wday]
    _wde = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")[_now.tm_wday]
    if _en:
        _say = "Today is %s (%s), local time %s%s." % (
            time.strftime("%d.%m.%Y.", _now), _wde, time.strftime("%H:%M:%S", _now),
            (" (" + _tz + ")") if _tz else "")
    else:
        _say = "Danas je %s (%s), trenutno vrijeme %s%s." % (
            time.strftime("%d.%m.%Y.", _now), _wdb, time.strftime("%H:%M:%S", _now),
            (" (" + _tz + ")") if _tz else "")
    return _sc_hit("time_date", {"say": _say, "now": time.strftime("%Y-%m-%dT%H:%M:%S", _now)})

