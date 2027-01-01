"""Extracted from gama_harness (_num_sr) into gama_core.text.num_sr; live harness context resolved at call time."""


def _num_sr(harness, x):
    """Decimal iz "31.000", "12.340,50", "12340.5"."""
    h = harness
    from decimal import Decimal as _D
    x = str(x).strip().replace(" ", "")
    if x.count(",") and x.count("."):
        x = x.replace(".", "").replace(",", ".")
    elif x.count(","):
        x = x.replace(",", ".")
    elif x.count("."):
        # "31.000"/"12.340" are thousands (groups of 3), "0.17" is a decimal
        _p = x.split(".")
        if len(_p) > 1 and all(len(y) == 3 for y in _p[1:]) and 1 <= len(_p[0]) <= 3:
            x = "".join(_p)
    return _D(x)

