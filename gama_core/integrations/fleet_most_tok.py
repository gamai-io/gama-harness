"""Extracted from gama_harness (_fleet_most_tok) into gama_core.integrations.fleet_most_tok; live harness context resolved at call time."""


def _fleet_most_tok(harness):
    h = harness
    CONFIG = h.CONFIG
    os = h.os
    for _k in ("GAMA_MOST_TOKEN", "GAMA_HC_TOKEN", "GAMA_HARNESS_TOKEN"):
        _v = str(os.environ.get(_k) or "").strip()
        if _v:
            return _v
    return str(CONFIG.get("hc_tok") or CONFIG.get("token") or "").strip()

