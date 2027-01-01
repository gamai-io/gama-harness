"""Extracted from gama_harness (_fmtnum) into gama_core.text.fmtnum; live harness context resolved at call time."""


def _fmtnum(harness, v):
    h = harness
    try:
        if isinstance(v, float) and v == int(v) and abs(v) < 1e15:
            return str(int(v))
        return ("%.6f" % round(float(v), 6)).rstrip("0").rstrip(".")
    except Exception:
        return str(v)

