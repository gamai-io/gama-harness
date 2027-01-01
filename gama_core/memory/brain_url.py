"""Extracted from gama_harness (_brain_url) into gama_core.memory.brain_url; live harness context resolved at call time."""


def _brain_url(harness):
    """GAMA_BRAIN_URL (default 127.0.0.1:8065) — nodes without a local brain use localnode."""
    h = harness
    os = h.os
    try:
        return str(os.environ.get("GAMA_BRAIN_URL") or "http://127.0.0.1:8065").rstrip("/")
    except Exception:
        return "http://127.0.0.1:8065"

