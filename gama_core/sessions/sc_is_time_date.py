"""Extracted from gama_harness (_sc_is_time_date) into gama_core.sessions.sc_is_time_date; live harness context resolved at call time."""


def _sc_is_time_date(harness, text):
    h = harness
    _SC_TIME_DATE_RE = h._SC_TIME_DATE_RE
    _re = h._re
    try:
        _t = str(text or "").strip()
        if not _re.match(_SC_TIME_DATE_RE, _t):
            return False
        # pitanja sa gradom/stranom regijom nemaju lokalni odgovor
        if _re.search(r"(?i)\b(?:u|in)\s+[A-ZŠĐČĆŽ][\wšđčćž]+\s*[?!.]*$", _t):
            return False
        return True
    except Exception:
        return False

