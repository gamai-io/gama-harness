"""Extracted from gama_harness (_fmt_sr) into gama_core.text.fmt_sr; live harness context resolved at call time."""


def _fmt_sr(harness, d):
    h = harness
    from decimal import Decimal as _D
    try:
        s = format(_D(d).quantize(_D("0.01")), "f")
    except Exception:
        return str(d)
    a, b = s.split(".") if "." in s else (s, "00")
    neg = a.startswith("-")
    a = a.lstrip("-")
    groups = []
    while len(a) > 3:
        groups.insert(0, a[-3:]); a = a[:-3]
    groups.insert(0, a)
    return ("-" if neg else "") + ".".join(groups) + "," + b

