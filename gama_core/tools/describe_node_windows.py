"""Extracted from gama_harness (_describe_node_windows) into gama_core.tools.describe_node_windows; live harness context resolved at call time."""


def _describe_node_windows(harness, node):
    """EYES_NODE_AWARE_V1: naslovi prozora na cvoru (HC 'windows') -> kratak opis ekrana te masine."""
    h = harness
    fleet_hc = h.fleet_hc
    try:
        r = fleet_hc(node, "windows", timeout=10)  # ROUT05: 10s (was 30s; the server hung for 180s)
        out = r.get("out") if isinstance(r, dict) else None
        wins = out.get("windows") if isinstance(out, dict) else None
        names = []
        if isinstance(wins, list):
            names = [str(w).strip() for w in wins if w and str(w).strip()]
        elif isinstance(wins, str):
            names = [ln.strip() for ln in wins.splitlines() if ln.strip()]
        if names:
            return "; ".join(names[:8])
    except Exception:
        pass
    return ""

