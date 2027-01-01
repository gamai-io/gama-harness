"""Extracted from gama_harness (_nt6_ics_parse) into gama_core.integrations.nt6_ics_parse; live harness context resolved at call time."""


def _nt6_ics_parse(harness, txt):
    h = harness
    _evs = []
    _cur = None
    for _raw in str(txt or "").splitlines():
        _ln = _raw.rstrip("\r")
        _u = _ln.strip().upper()
        if _u == "BEGIN:VEVENT":
            _cur = {}
            continue
        if _u == "END:VEVENT":
            if _cur is not None:
                _evs.append(_cur)
            _cur = None
            continue
        if _cur is None or ":" not in _ln:
            continue
        _k, _v = _ln.split(":", 1)
        _k = _k.split(";")[0].strip().upper()
        if _k:
            _cur[_k] = _v
    return _evs

