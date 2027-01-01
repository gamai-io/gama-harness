"""Extracted from gama_harness (_export_scrub_deep) into gama_core.integrations.export_scrub_deep; live harness context resolved at call time."""


def _export_scrub_deep(harness, v):
    """EXPORT_SCRUB_V1: recursively scrub strings with _secret_scrub (recognized + configured/env secrets)."""
    h = harness
    _export_scrub_deep = h._export_scrub_deep
    _secret_scrub = h._secret_scrub
    if isinstance(v, str):
        try:
            return _secret_scrub(v)
        except Exception:
            return v
    if isinstance(v, list):
        return [_export_scrub_deep(x) for x in v]
    if isinstance(v, dict):
        return {k: _export_scrub_deep(x) for k, x in v.items()}
    return v

