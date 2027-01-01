"""Extracted from gama_harness (_nt4_first_json) into gama_core.tools.nt4_first_json; live harness context resolved at call time."""


def _nt4_first_json(harness, txt):
    """Izvuci prvi balansirani {...} iz teksta i parsiraj ga (string/escape aware)."""
    h = harness
    json = h.json
    _s = str(txt or "")
    _i = _s.find("{")
    while _i >= 0:
        _depth = 0
        _q = False
        _esc = False
        for _j in range(_i, min(len(_s), _i + 200000)):
            _ch = _s[_j]
            if _q:
                if _esc:
                    _esc = False
                elif _ch == "\\":
                    _esc = True
                elif _ch == '"':
                    _q = False
                continue
            if _ch == '"':
                _q = True
            elif _ch == "{":
                _depth += 1
            elif _ch == "}":
                _depth -= 1
                if _depth == 0:
                    try:
                        return json.loads(_s[_i:_j + 1])
                    except Exception:
                        break
        _i = _s.find("{", _i + 1)
    return None

