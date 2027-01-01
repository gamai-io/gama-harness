"""Extracted from gama_harness (_supervisor_parse) into gama_core.runtime.supervisor_parse; live harness context resolved at call time."""


def _supervisor_parse(harness, txt):
    """Izvuci strogi JSON iz odgovora. Nevalidno -> (None, razlog)."""
    h = harness
    _re = h._re
    json = h.json
    try:
        _s = str(txt or "").strip()
        if not _s:
            return None, "empty"
        # skini ```json ograde i nadji prvi {...}
        _s = _re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", _s).strip()
        _m = _re.search(r"\{.*\}", _s, _re.S)
        if not _m:
            return None, "no_json"
        _d = json.loads(_m.group(0))
        if not isinstance(_d, dict):
            return None, "not_obj"
        _v = str(_d.get("verdict") or "").strip().lower()
        if _v not in ("done", "continue", "blocked"):
            return None, "bad_verdict"
        return _d, ""
    except Exception as _e:
        return None, "parse:%s" % str(_e)[:60]

