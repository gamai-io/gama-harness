"""Extracted from gama_harness (_fc_check_write) into gama_core.validation.fc_check_write; live harness context resolved at call time."""


def _fc_check_write(harness, sid, path, new_sha=None):
    h = harness
    _fc_empty_check = h._fc_empty_check
    _fc_sid = h._fc_sid
    try:
        import gama_file_conflict as _GFC
        return _GFC.check_write(_fc_sid(sid), path, new_sha=new_sha)
    except Exception:
        return _fc_empty_check()

