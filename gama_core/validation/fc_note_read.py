"""Extracted from gama_harness (_fc_note_read) into gama_core.validation.fc_note_read; live harness context resolved at call time."""


def _fc_note_read(harness, sid, path, sha=None):
    h = harness
    _fc_sid = h._fc_sid
    try:
        import gama_file_conflict as _GFC
        return _GFC.note_read(_fc_sid(sid), path, sha=sha)
    except Exception:
        return None

