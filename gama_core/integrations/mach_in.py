"""Extracted from gama_harness (_mach_in) into gama_core.integrations.mach_in; live harness context resolved at call time."""


def _mach_in(harness, txt):
    h = harness
    _HC_MACHINES = h._HC_MACHINES
    t = " " + (txt or "").lower() + " "
    for m in _HC_MACHINES:
        for suf in ("", "u", "a"):
            if (" " + m + suf + " ") in t:
                return "kuca" if m == "kuća" else m
    return None

