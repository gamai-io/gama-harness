"""Extracted from gama_harness (_require_sandbox_enabled) into gama_core.security.require_sandbox_enabled; live harness context resolved at call time."""


def _require_sandbox_enabled(harness):
    """GAMA_REQUIRE_SANDBOX=1: plain shell/run must run inside an OS sandbox or fail closed."""
    h = harness
    os = h.os
    try:
        if str(os.environ.get("GAMA_REQUIRE_SANDBOX", "") or "").strip().lower() in (
                "1", "true", "on", "yes"):
            return True
        return str(os.environ.get("GAMA_SANDBOX_EXEC", "") or "").strip().lower() in (
            "strict", "all")
    except Exception:
        return False

