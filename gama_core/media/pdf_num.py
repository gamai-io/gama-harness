"""Extracted from gama_harness (_pdf_num) into gama_core.media.pdf_num; live harness context resolved at call time."""


def _pdf_num(harness, x):
    h = harness
    try:
        s = "{:,.2f}".format(float(x))
    except Exception:
        return str(x)
    return s.replace(",", "X").replace(".", ",").replace("X", ".")

