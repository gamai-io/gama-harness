"""Extracted from gama_harness (_local_file_blocked) into gama_core.security.local_file_blocked; live harness context resolved at call time."""


def _local_file_blocked(harness, p):
    """FILE_LOCAL_GUARD_V1: do not read/write secrets via file_* on the local host."""
    h = harness
    os = h.os
    try:
        _b = os.path.basename(str(p or "")).lower()
        _d = os.path.dirname(os.path.abspath(str(p or ""))).lower()
        if _b.startswith(".env") or _b.endswith((".key", ".pem", ".p12", ".pfx")):
            return True
        if "/.ssh/" in _d or _d.endswith("/.ssh") or "/.gnupg" in _d:
            return True
    except Exception:
        pass
    return False

