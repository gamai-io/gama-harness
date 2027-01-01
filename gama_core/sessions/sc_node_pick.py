"""Extracted from gama_harness (_sc_node_pick) into gama_core.sessions.sc_node_pick; live harness context resolved at call time."""


def _sc_node_pick(harness, t):
    h = harness
    _re = h._re
    _t = " " + str(t or "") + " "
    for _stem, _canon in (("nodev2", "nodev2"), ("vast", "vast"), ("workstation", "workstation"),
                          ("dispcer", "workstation"), ("dipscer", "workstation"), ("dispc", "workstation"),
                          ("dispec", "workstation"), ("nodeb", "nodeb"), ("kuc", "kuca"),
                          ("server", "server"), ("remote1", "remote1"), ("nodel3", "nodel3"),
                          ("localnode", "localnode"), ("tablet", "tablet"), ("telefon", "tablet"),
                          ("moto", "moto")):
        if _stem in _t:
            return _canon
    try:
        if _re.search(r"\blab(?:a|u|om)?\b", _t):
            return "nodev2"
    except Exception:
        pass
    return None

