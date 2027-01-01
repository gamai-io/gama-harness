"""Extracted from gama_harness (_tool_limit_n) into gama_core.tools.tool_limit_n; live harness context resolved at call time."""


def _tool_limit_n(harness):
    h = harness
    os = h.os
    raw = str(os.environ.get("GAMA_TOOL_LIMIT", "") or "").strip().lower()
    if not raw or raw in ("0", "full", "max", "all", "none", "off"):
        return 0
    try:
        return max(0, int(raw))
    except Exception:
        return 0

