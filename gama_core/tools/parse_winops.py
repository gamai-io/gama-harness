"""Extracted from gama_harness (_parse_winops) into gama_core.tools.parse_winops; live harness context resolved at call time."""


def _parse_winops(harness, text):
    h = harness
    _WIN_VERB = h._WIN_VERB
    _app_between = h._app_between
    _mach_in = h._mach_in
    re = h.re
    tl = (text or "").lower()
    ops = []
    mac_all = _mach_in(tl)
    for mm in re.finditer(r"(otvori|pokreni|startuj)\s+([a-z0-9čćšžđ\.\-]+)\s+(?:na|u|preko)\s+([a-z0-9čćšžđ]+)", tl):
        mac = _mach_in(" " + mm.group(3) + " ") or mac_all
        if mac:
            ops.append(("open", mm.group(2), mac))
    for mm in re.finditer(r"(minimiziraj|minimiziram|\bmin\b|skloni|maksimiziraj|\bmax\b|fokusiraj|aktiviraj|prika\u017ei|prikazi|zatvori)\s+([a-z0-9čćšžđ\.\- ]{2,24}?)(?:\s+(?:na|u|preko)\s+([a-z0-9čćšžđ]+)|\s*$|\s+i\s)", tl):
        verb = _WIN_VERB.get(mm.group(1).strip())
        mac = _mach_in(" " + (mm.group(3) or "") + " ") or mac_all
        app = _app_between(mm.group(2), mac) if mac else mm.group(2).strip()
        if verb and mac and app:
            ops.append((verb, app, mac))
    # dedup
    seen = set(); out = []
    for o in ops:
        if o not in seen:
            seen.add(o); out.append(o)
    return out

