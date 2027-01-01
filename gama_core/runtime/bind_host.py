"""Extracted from gama_harness (_bind_host) into gama_core.runtime.bind_host; live harness context resolved at call time."""


def _bind_host(harness):
    """PRODUCT_BIND_V1: external profile binds only localhost; owner keeps 0.0.0.0."""
    h = harness
    os = h.os
    _h = str(os.environ.get("GAMA_HOST") or os.environ.get("HARNESS_HOST") or "").strip()
    if _h:
        return _h
    return "127.0.0.1"  # loopback by default; set GAMA_HOST=0.0.0.0 explicitly for containers/remote

