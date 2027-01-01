"""Extracted from gama_harness (_ponuda_num) into gama_core.business.ponuda_num; live harness context resolved at call time."""


def _ponuda_num(harness, x):
    """PONUDA_NUM_V1: '13.200,00' and '13200.0' and '1.234.567' -> Decimal (without double VAT)."""
    h = harness
    from decimal import Decimal as _D
    try:
        s = str(x).strip().replace(" ", "")
        if not s:
            return _D("0")
        if "," in s and "." in s:
            if s.rfind(",") > s.rfind("."):
                s = s.replace(".", "").replace(",", ".")
            else:
                s = s.replace(",", "")
        elif "," in s:
            s = s.replace(".", "").replace(",", ".")
        elif s.count(".") > 1:
            s = s.replace(".", "")
        return _D(s)
    except Exception:
        return _D("0")

