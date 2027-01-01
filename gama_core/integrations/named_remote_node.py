"""Extracted from gama_harness (_named_remote_node) into gama_core.integrations.named_remote_node; live harness context resolved at call time."""


def _named_remote_node(harness, text):
    """EYES_NODE_AWARE_V1 (V17): return a NON-LOCAL HC node if explicitly named, otherwise None.
    Prevents the 'ekran' fastpath from returning a description of the LOCAL machine (localnode) when the user asks for another node (e.g. nodeb)."""
    h = harness
    _folda = h._folda
    _is_local_target = h._is_local_target
    try:
        t = _folda((text or "").lower())
        for stem, canon in (("nodeb", "nodeb"), ("kuc", "kuca"), ("kuć", "kuca"),
                            ("server", "server"), ("disp", "workstation"), ("remote1", "remote1"),
                            ("nodel3", "nodel3"), ("vast", "vast"), ("tablet", "tablet"),
                            ("moto", "moto"), ("telefon", "tablet")):
            if stem in t:
                try:
                    if _is_local_target(canon):
                        continue
                except Exception:
                    pass
                return canon
    except Exception:
        pass
    return None

