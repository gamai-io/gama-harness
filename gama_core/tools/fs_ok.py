"""Extracted from gama_harness (gama_fs_ok); live harness context resolved at call time."""


def fs_ok(harness, p, create=False):
    """FS_ROOTS_V2: realpath if under an allowed root, not a pseudo-system or sensitive name."""
    h = harness
    DATA_DIR = h.DATA_DIR
    WORKDIR = h.WORKDIR
    _CUR_SID_V = h._CUR_SID_V
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _FS_DENY = h._FS_DENY
    _FS_DENY_ABS = h._FS_DENY_ABS
    _FS_ROOTS = h._FS_ROOTS
    _external_profile = h._external_profile
    _fs_deny_name = h._fs_deny_name
    _no_limit = h._no_limit
    _nt_real = h._nt_real
    _owner_active = h._owner_active
    _product_desktop = h._product_desktop
    _sess_can_access = h._sess_can_access
    _superadmin = h._superadmin
    _tenant_fs_enabled = h._tenant_fs_enabled
    _tenant_fs_roots = h._tenant_fs_roots
    _token_admin_ok = h._token_admin_ok
    os = h.os
    r = _nt_real(p or "")
    if not r:
        return None
    # SECRET_ALWAYS_DENY_V1 (2026-11-28): tajne putanje se odbijaju I za vlasnika/superadmina.
    _rp_deny = os.path.realpath(r)
    for _a in _FS_DENY_ABS:
        if _rp_deny == _a or _rp_deny.startswith(str(_a).rstrip("/") + "/"):
            return None
    if _rp_deny.startswith("/tmp/opencode/"):
        return None
    try:
        if _fs_deny_name(_rp_deny):
            _wd_code = os.path.realpath(WORKDIR)
            if not (_rp_deny.startswith(_wd_code + os.sep) and _rp_deny.endswith(".py")):
                return None
    except Exception:
        pass
    try:  # SUPERADMIN_FULL_FS_V1: superadmin/no_limit = full access like opencode (except tenant mode)
        if (_no_limit() or _superadmin(str(_CUR_SID_V.get() or ""))) and not _tenant_fs_enabled():
            if create:
                try:
                    os.makedirs(os.path.dirname(r) or "/", exist_ok=True)
                except Exception:
                    pass
            return r
    except Exception:
        pass
    try:  # UPLOADS_FS_SCOPE_V1: uploads/<sid> only for that session owner (same rule as /download)
        _up_root_f = os.path.realpath(os.path.join(DATA_DIR, "uploads"))
        if _rp_deny.startswith(_up_root_f + os.sep):
            _ftok = str(_CUR_TOKEN_V.get() or "")
            if not _token_admin_ok(_ftok):
                _urel = os.path.relpath(_rp_deny, _up_root_f).split(os.sep)[0]
                if not (_ftok and _sess_can_access(_urel, _ftok, False)):
                    return None
    except Exception:
        pass
    if _product_desktop() and not _tenant_fs_enabled():
        # DESKTOP_OPEN_V1: the user's own machine is the workspace (opencode parity): full FS,
        # except explicit secret paths above and dotfiles/creds below (code .py files allowed).
        if _fs_deny_name(r) and not (r.lower().endswith(".py")
                                      and r.startswith(os.path.realpath(WORKDIR) + os.sep)):
            return None
        if create:
            try:
                os.makedirs(os.path.dirname(r) or ".", exist_ok=True)
            except Exception:
                pass
        return r
    if _tenant_fs_enabled():
        if not any(_rp_deny == rr or _rp_deny.startswith(rr.rstrip("/") + "/")
                   for rr in _tenant_fs_roots()):
            return None
    # vaze i za owner bypass (osim SECRET_ALWAYS_DENY_ABS gore).
    for d in _FS_DENY:
        if r == d or r.startswith(d + "/"):
            return None
    if _fs_deny_name(r):
        # FS_DENY_OWNER_CODE_V1 (Codex review): regex token/secret hvata i harness module
        # like gama_token_budget.py; owner may read/edit .py code in WORKDIR
        # (SECRET_ALWAYS_DENY gore i dalje vazi za tajne putanje/fajlove).
        _wd = os.path.realpath(WORKDIR)
        if not (_owner_active() and _wd and r.startswith(_wd + os.sep) and r.endswith(".py")):
            return None
    if _owner_active():  # OWNER_FS_BYPASS_V1
        if create:
            try:
                os.makedirs(os.path.dirname(r) or "/", exist_ok=True)
            except Exception:
                pass
        return r
    _dyn = []
    try:
        _bench_mode = str(os.environ.get("GAMA_SWE_GUARD", "0")) in ("1", "true", "on", "yes")
        # FS_BENCH_BASE_GUARDED_V1 (2026-12-10, audit): GAMA_SWE_BASE se dodaje u allowlist
        if _bench_mode:
            _cands = [os.environ.get("GAMA_SWE_BASE")]
        else:
            _cands = []
        if _bench_mode:
            _cands.append(os.environ.get("GAMA_PROJECT_DIR"))
        for _c in _cands:
            if _c and os.path.isdir(_c):
                _dyn.append(_c)
        # FS_NO_SESSION_DIR_V1 (2026-12-10): do NOT add "last session dir" to the allowlist —
    except Exception:
        _dyn = []
    _extra_roots = list(_tenant_fs_roots()) if _external_profile() else []
    for root in list(_FS_ROOTS) + _extra_roots + _dyn:
        rr = os.path.realpath(root)
        if r == rr or r.startswith(rr.rstrip("/") + "/"):
            if create:
                try:
                    os.makedirs(os.path.dirname(r) or rr, exist_ok=True)
                except Exception:
                    pass
            return r
    return None


