"""Extracted from gama_harness (_mfe_ok) into gama_core.validation.mfe_ok; live harness context resolved at call time."""


def _mfe_ok(harness, p):
    """MULTI_FILE_EDIT_V1: realpath must be under an allowed root and not in a pseudo-system."""
    h = harness
    _MFE_DENY = h._MFE_DENY
    _MFE_ROOTS = h._MFE_ROOTS
    _external_profile = h._external_profile
    _fs_deny_name = h._fs_deny_name
    _nt_real = h._nt_real
    _owner_active = h._owner_active
    _tenant_fs_roots = h._tenant_fs_roots
    os = h.os
    _r = _nt_real(p or "")
    if not _r:
        return None
    if _owner_active():  # OWNER_FS_BYPASS_V1
        return _r
    for _d in _MFE_DENY:
        if _r == _d or _r.startswith(_d + "/"):
            return None
    if _fs_deny_name(_r):  # FS_ROOTS_V2: i multi_file_edit odbija .ssh/.env/tajne
        return None
    _mroots = list(_MFE_ROOTS) + (list(_tenant_fs_roots()) if _external_profile() else [])
    for _root in _mroots:
        _rr = os.path.realpath(_root)
        if _r == _rr or _r.startswith(_rr.rstrip("/") + "/"):
            return _r
    return None

