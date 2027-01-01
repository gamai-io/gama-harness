"""Extracted from gama_harness (_product_desktop) into gama_core.runtime.product_desktop; live harness context resolved at call time."""


def _product_desktop(harness):
    """DESKTOP_OPEN_V1: the public desktop product is a single-user local agent on the user's
    own machine (like opencode/Claude Code). Permission modes and rules stay the control surface;
    the legacy regex intent gates, tenant FS jail and auto-continue loops are off in this mode
    unless GAMA_PRODUCT_STRICT=1 is set explicitly."""
    h = harness
    _external_profile = h._external_profile
    os = h.os
    try:
        if str(os.environ.get("GAMA_PRODUCT_STRICT", "0")).strip().lower() in ("1", "true", "on", "yes"):
            return False
        return _external_profile()
    except Exception:
        return False

