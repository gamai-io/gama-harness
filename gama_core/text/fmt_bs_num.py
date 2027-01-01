"""Extracted from gama_harness (_fmt_bs_num) into gama_core.text.fmt_bs_num; live harness context resolved at call time."""


def _fmt_bs_num(harness, x, dec=2):
    """ROUT-07 (2026-10-21): number in Bosnian style (thousands '.', decimals ',')."""
    h = harness
    try:
        _s = ("%0.*f" % (int(dec), float(x)))
        _p = _s.split(".")
        _ip = _p[0]
        _neg = _ip.startswith("-")
        if _neg:
            _ip = _ip[1:]
        _g = []
        while len(_ip) > 3:
            _g.insert(0, _ip[-3:])
            _ip = _ip[:-3]
        _g.insert(0, _ip)
        _out = ".".join(_g)
        if _neg:
            _out = "-" + _out
        if int(dec) > 0 and len(_p) > 1:
            _out += "," + _p[1]
        return _out
    except Exception:
        return str(x)

