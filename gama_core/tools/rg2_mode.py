"""Extracted from gama_harness (_rg2_mode) into gama_core.tools.rg2_mode; live harness context resolved at call time."""


def _rg2_mode(harness):
    h = harness
    os = h.os
    _m = str(os.environ.get("GAMA_REVIEW_PIPELINE", "warn") or "warn").strip().lower()
    if _m in ("0", "false", "no", "off", "none", "disabled"):
        return "off"
    if _m in ("enforce", "strict", "block", "1", "true", "on", "yes"):
        return "enforce"
    return "warn"

