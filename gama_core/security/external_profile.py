"""Extracted from gama_harness (_external_profile) into gama_core.security.external_profile; live harness context resolved at call time."""


def _external_profile(harness):
    """PRODUCT_EXTERNAL_V1: profile for users outside the team (default-deny, localhost bind)."""
    h = harness
    os = h.os
    sys = h.sys
    try:
        # PUBLIC_DESKTOP_LOCK_V1: the shipped desktop binary is always the public external product,
        # regardless of stale config.env/env overrides, unless an explicit operator flag is set.
        if getattr(sys, "frozen", False) and str(os.environ.get("GAMA_ALLOW_OPERATOR", "0")).strip().lower() not in ("1", "true", "on", "yes"):
            return True
        _pv = str(os.environ.get("GAMA_PROFILE", "") or "").strip().lower()
        return ((_pv == "external") or (_pv == "")
                or str(os.environ.get("GAMA_PUBLIC", "0")).strip().lower() in ("1", "true", "on", "yes"))
    except Exception:
        return False

