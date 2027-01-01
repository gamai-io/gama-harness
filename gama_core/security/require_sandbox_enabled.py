"""Extracted from gama_harness (_require_sandbox_enabled) into gama_core.security.require_sandbox_enabled; live harness context resolved at call time."""


def _require_sandbox_enabled(harness):
    """GAMA_REQUIRE_SANDBOX=1: plain shell/run must run inside an OS sandbox or fail closed."""
    h = harness
    os = h.os
    try:
        return str(os.environ.get("GAMA_REQUIRE_SANDBOX", "") or "").strip().lower() in (
            "1", "true", "on", "yes")
    except Exception:
        return False

