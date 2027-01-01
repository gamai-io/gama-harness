"""Extracted from gama_harness (_fs_deny_name) into gama_core.security.fs_deny_name; live harness context resolved at call time."""


def _fs_deny_name(harness, r):
    """FS_ROOTS_V2: osjetljivi segment/ime (tajne, kljucevi, env) — zabranjen i pod dozvoljenim rootom."""
    h = harness
    _FS_DENY_ABS = h._FS_DENY_ABS
    _FS_DENY_NAME = h._FS_DENY_NAME
    _FS_DENY_SEG = h._FS_DENY_SEG
    _re = h._re
    os = h.os
    try:
        _r = str(r or "")
        _parts = [p for p in _r.split("/") if p]
        if any(p in _FS_DENY_SEG for p in _parts):
            return True
        x = os.path.basename(_r)
        if x in (".env", ".netrc", ".pgpass", "credentials", "authorized_keys",
                 ".npmrc", ".pypirc", ".git-credentials", ".htpasswd", ".dockercfg"):
            return True
        if x.startswith(".env.") or x.endswith((".env", ".env.local", ".env.production", ".env.development")):
            return True
        if x.startswith("id_rsa") or x.startswith("id_ed25519") or x.endswith(
                (".pem", ".key", ".kdbx", ".p12", ".pfx", ".jks", ".keystore")):
            return True
        if _re.match(r"(?i)^(secrets?|service[-_]?account)[.-].*\.json$", x):
            return True
        if _FS_DENY_NAME.search(x):
            return True
        _rr_d = os.path.realpath(_r)
        for a in _FS_DENY_ABS:
            _aa = str(a)
            if (_r == _aa or _r.startswith(_aa.rstrip("/") + "/")
                    or _rr_d == _aa or _rr_d.startswith(_aa.rstrip("/") + "/")):
                return True
    except Exception:
        pass
    return False

