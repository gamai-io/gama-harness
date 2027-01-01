"""Extracted from gama_harness (_scope_uid_from_token) into gama_core.security.scope_uid_from_token; live harness context resolved at call time."""


def _scope_uid_from_token(harness, tok):
    h = harness
    _is_owner_token = h._is_owner_token
    _token_admin_ok = h._token_admin_ok
    hashlib = h.hashlib
    try:
        _t = str(tok or "")
        if not _t:
            return ""
        # ADMIN_EPH_OWNER_V1: treat admin-scope eph token (superadmin invite) as owner
        if _is_owner_token(_t) or _token_admin_ok(_t):
            return ""
        return hashlib.sha256(_t.encode("utf-8", "replace")).hexdigest()[:12]
    except Exception:
        return ""

