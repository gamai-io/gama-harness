"""Extracted from gama_harness (_app_between) into gama_core.text.app_between; live harness context resolved at call time."""


def _app_between(harness, seg, machine):
    h = harness
    re = h.re
    seg = seg.lower()
    for stop in (machine, machine + "u", machine + "a"):
        if stop and stop in seg:
            seg = seg.split(stop)[0]
    for w in ("prozor", "window", "proizor", "i ", "pa ", "onda ", "molim", "sada", "sad", "te "):
        seg = seg.replace(w, " ")
    return re.sub(r"[^a-z0-9čćšžđ\.\- ]", "", seg).strip()

