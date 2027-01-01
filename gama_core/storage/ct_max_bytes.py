"""Extracted from gama_harness (_ct_max_bytes) into gama_core.storage.ct_max_bytes; live harness context resolved at call time."""


def _ct_max_bytes(harness):
    """CHANGES_SIZE_CAP_V1: max file size for the before/after copy (default 8 MB)."""
    h = harness
    os = h.os
    try:
        _mb = float(os.environ.get("GAMA_CHANGES_MAX_MB", "8"))
    except Exception:
        _mb = 8.0
    if _mb <= 0:
        return 8 * 1024 * 1024
    return int(_mb * 1024 * 1024)

