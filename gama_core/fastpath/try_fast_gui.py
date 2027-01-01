"""Extracted from gama_harness (try_fast_gui) into gama_core.fastpath.try_fast_gui; live harness context resolved at call time."""


def try_fast_gui(harness, text):
    h = harness
    APP_ALIASES = h.APP_ALIASES
    NODE_ALIASES = h.NODE_ALIASES
    _fastpath_off = h._fastpath_off
    _re = h._re
    if _fastpath_off():
        return None
    t = text if isinstance(text, str) else str(text)
    m = _re.search(r'\b(?:otvori|pokreni|open|run|startuj|upali)\s+([A-Za-z0-9_\-\.]+)\s+(?:na|u|preko)\s+([A-Za-z0-9_]+)', t, _re.I)
    if m:
        app = m.group(1)
        tok = m.group(2).lower()
    else:
        m2 = _re.search(r'\b(?:otvori|pokreni|open|run|startuj|upali)\s+(?:na|u|preko)\s+([A-Za-z0-9_]+)\s+([A-Za-z0-9_\-\.]+)', t, _re.I)
        if not m2:
            return None
        tok = m2.group(1).lower()
        app = m2.group(2)
    node = None
    for n, al in NODE_ALIASES.items():
        if tok == n or tok in al:
            node = n
            break
    if not node or app.lower() in ("fajl", "file", "proces", "program"):
        return None
    _al = APP_ALIASES.get(app.lower())
    if _al:
        app = _al[0]
    mt = _re.search(r'\bi\s+(?:ukucaj|upisi|upiši|napisi|napiši|type|utipkaj)\s+(.+)', t, _re.I)
    return (node, app, (mt.group(1).strip() if mt else ""))

