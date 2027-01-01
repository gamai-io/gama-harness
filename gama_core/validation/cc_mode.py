"""Extracted from gama_harness (_cc_mode) into gama_core.validation.cc_mode; live harness context resolved at call time."""


def _cc_mode(harness):
    h = harness
    os = h.os
    _v = str(os.environ.get("GAMA_CODE_CONSTRAINT", "enforce") or "enforce").strip().lower()
    if _v in ("0", "false", "off", "no", "none", "disabled"):
        return "off"
    if _v in ("warn", "warning", "soft", "log"):
        return "warn"
    return "enforce"

