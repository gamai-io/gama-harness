"""Extracted from gama_harness (_sid_ok) into gama_core.sessions.sid_ok; live harness context resolved at call time."""


def _sid_ok(harness, s):
    """SID_GUARD_V1 (2026-11-22): sprijeci traversal/JS stringove u sid-u."""
    h = harness
    try:
        _s = str(s or "")
        if not _s or len(_s) > 200:
            return False
        if any(ord(_c) < 32 for _c in _s):   # SID_CTRL_V1: \n/\r/\t nisu dozvoljeni u sidu
            return False
        return not any(x in _s for x in ("..", "\\", "/", "\x00", "<", ">", "\"", "'"))
    except Exception:
        return False

