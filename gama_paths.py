# -*- coding: utf-8 -*-
"""MODULARIZACIJA FAZA 2: putanje/roots (1:1 iz gama_harness.py)."""
import os

def _ct_safe_path(p):
    """CHANGES_V1: realpath samo ako nije pseudo-sistem (/proc /sys /dev /boot /run)."""
    _rp = _nt_real(p or "")
    if not _rp:
        return None
    for _d in _FS_DENY:
        if _rp == _d or _rp.startswith(_d + "/"):
            return None
    return _rp

_NT_EXTRA_ROOTS = tuple(x.strip() for x in str(os.environ.get("GAMA_NT_EXTRA_ROOTS", "/tmp/repotest")).split(":") if x.strip())

_PROJ_ROOT = tuple(x.strip() for x in str(os.environ.get("GAMA_PROJECT_DIR", "")).split(":") if x.strip())
# SWE_BASE_NT_ROOTS_V1 (2026-12-12): bench baza (/opt/swebench) nije bila u native-tools allowlisti ->
# `test_run` je vracao "cwd nije dozvoljen ili ne postoji" iako direktorij postoji (5692, 21:44).
_SWE_ROOT = tuple(x.strip() for x in str(os.environ.get("GAMA_SWE_BASE", "")).split(":") if x.strip())
# ROOTLESS_SHARED_ROOTS_V1: pod rootless /root nije citljiv -> shared kopije u allowlisti.
_SR_PATHS = os.environ.get("GAMA_SHARED_ROOT") or (
    "/var/lib/gama/shared" if os.path.isdir("/var/lib/gama/shared") and not os.access("/root", os.X_OK) else "")
_SHARED_ROOTS = tuple(os.path.join(_SR_PATHS, _n) for _n in ("gama_repos", "gama_out", ".agents", "workspace")) if _SR_PATHS else ()
_NT_ROOTS = tuple(dict.fromkeys(("/opt/gama-harness/gama_repos", "/opt/gama-harness", "/tmp/gama_work", "/tmp/gama_shots",
                                 "/opt/gama-harness/gama_out", "/tmp/gamacode_subwt",
                                 "/tmp", "/root") + _SHARED_ROOTS + _NT_EXTRA_ROOTS + _PROJ_ROOT + _SWE_ROOT))  # GENERAL_ROOTS_V1: agent radi u /tmp i /root

def _nt_real(p):
    try:
        return os.path.realpath(str(p))
    except Exception:
        return ""

def _nt_in_roots(p, create=False):
    """NATIVE_TOOLS_1_V1: vrati realpath ako je pod dozvoljenim korijenima, inace None (403)."""
    _r = _nt_real(p or "")
    if not _r:
        return None
    for _root in _NT_ROOTS:
        _rr = os.path.realpath(_root)
        if _r == _rr or _r.startswith(_rr.rstrip("/") + "/"):
            if create:
                try:
                    os.makedirs(_rr, exist_ok=True)
                except Exception:
                    pass
            return _r
    return None

_FS_DENY = ("/proc", "/sys", "/dev", "/boot", "/run")
