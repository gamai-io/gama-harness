"""Extracted from gama_harness (_wa_num) into gama_core.integrations.wa_num; live harness context resolved at call time."""


def _wa_num(harness, n):
    h = harness
    _re = h._re
    d = _re.sub(r"\D", "", str(n or ""))
    if d.startswith("00"):
        d = d[2:]
    if d.startswith("0"):
        d = "387" + d[1:]
    if len(d) in (8, 9) and not d.startswith("387"):
        d = "387" + d
    return d

