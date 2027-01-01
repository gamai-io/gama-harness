"""Extracted from gama_harness (_stop_file_legacy) into gama_core.runtime.stop_file_legacy; live harness context resolved at call time."""


def _stop_file_legacy(harness, sid=None):
    """STOP_LEGACY_V1: old sanitized marker (reading/deleting works for migration)."""
    h = harness
    WORKDIR = h.WORKDIR
    _re = h._re
    _stop_file = h._stop_file
    os = h.os
    if not sid:
        return None
    _safe = _re.sub(r"[^A-Za-z0-9_.@-]", "_", str(sid))[:80]
    _p = os.path.join(WORKDIR, "stop_%s.txt" % _safe)
    return _p if _p != _stop_file(sid) else None

