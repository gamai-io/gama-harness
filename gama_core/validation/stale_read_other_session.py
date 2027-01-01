"""Extracted from gama_harness (_stale_read_other_session) into gama_core.validation.stale_read_other_session; live harness context resolved at call time."""


def _stale_read_other_session(harness, sid, path):
    """SWARM_FILE_CONFLICT_V1: if the stale change was made by a known other session -> warning."""
    h = harness
    _fc_sid = h._fc_sid
    try:
        import gama_file_conflict as _GFC
        _chk = _GFC.check_write(_fc_sid(sid), path)
        if _chk.get("conflict") and _chk.get("other_sids"):
            return list(_chk.get("other_sids") or [])
    except Exception:
        pass
    return []

