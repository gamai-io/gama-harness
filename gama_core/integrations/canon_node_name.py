"""Extracted from gama_harness (_canon_node_name) into gama_core.integrations.canon_node_name; live harness context resolved at call time."""


def _canon_node_name(harness, v):
    """NODE_CANON_V1: 'contabu'/'workstationu'/'rnt' -> canonical node name (for hc host/machine)."""
    h = harness
    NODE_ALIASES = h.NODE_ALIASES
    s = str(v or "").strip().lower()
    if not s:
        return ""
    for n, al in NODE_ALIASES.items():
        if s == n or s in al:
            return n
    return s

