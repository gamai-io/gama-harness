"""Extracted from gama_harness (_eg_hc_text) into gama_core.integrations.eg_hc_text; live harness context resolved at call time."""


def _eg_hc_text(harness, node, cmd, timeout=25):
    """EVAL_GUARD_V1: tekst iz HC odgovora (ugnijezden out)."""
    h = harness
    fleet_hc = h.fleet_hc
    try:
        r = fleet_hc(node, cmd, timeout=timeout)
    except Exception:
        return "", "hc greska"
    o = (r or {}).get("out")
    for _ in range(5):
        if isinstance(o, dict) and isinstance(o.get("out"), (str, dict)):
            o = o.get("out")
            continue
        break
    return str(o or ""), str((r or {}).get("err") or "")

