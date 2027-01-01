"""Extracted from gama_harness (_rg2_timeout) into gama_core.tools.rg2_timeout; live harness context resolved at call time."""


def _rg2_timeout(harness):
    h = harness
    os = h.os
    try:
        _t = int(os.environ.get("GAMA_REVIEW_PIPELINE_TIMEOUT", "120") or 120)
    except Exception:
        _t = 120
    return max(10, min(300, _t))

