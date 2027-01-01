"""Extracted from gama_harness (_ponuda_words) into gama_core.business.ponuda_words; live harness context resolved at call time."""


def _ponuda_words(harness, s):
    h = harness
    _re = h._re
    try:
        _nw = {"jedan": "1", "jedna": "1", "jedno": "1", "dva": "2", "dvije": "2", "dve": "2", "tri": "3",
               "cetiri": "4", "\u010detiri": "4", "pet": "5", "sest": "6", "\u0161est": "6", "sedam": "7",
               "osam": "8", "devet": "9", "deset": "10"}
        return _re.sub(r"(?i)\b(" + "|".join(_nw) + r")\b", lambda m: _nw[m.group(1).lower()], str(s or ""))
    except Exception:
        return s

