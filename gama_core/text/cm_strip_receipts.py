"""Extracted from gama_harness (_cm_strip_receipts) into gama_core.text.cm_strip_receipts; live harness context resolved at call time."""


def _cm_strip_receipts(harness, _t):
    """CODE_MODE_CLEAN_V2: brise ugnijezdene _gtl_receipt/_sigil dict-ove iz teksta."""
    h = harness
    for _k in ("'_gtl_receipt'", "'_sigil'"):
        _i = 0
        while True:
            _j = _t.find(_k, _i)
            if _j < 0:
                break
            _c = _t.find("{", _j)
            if _c < 0:
                break
            _d, _e = 0, _c
            while _e < len(_t):
                if _t[_e] == "{":
                    _d += 1
                elif _t[_e] == "}":
                    _d -= 1
                    if _d == 0:
                        break
                _e += 1
            _st = _t.rfind(", ", 0, _j)
            _cut = _st + 2 if (0 <= _st <= _j) else _j
            _t = _t[:_cut] + _t[_e + 1:]
            _i = _cut
    return _t

