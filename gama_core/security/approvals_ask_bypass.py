"""Extracted from gama_harness (_approvals_ask_bypass) into gama_core.security.approvals_ask_bypass; live harness context resolved at call time."""


def _approvals_ask_bypass(harness):
    """OWNER_OR_GRANT_ONLY_V1: approval bypass only for owner token/sid or explicit
    superadmin grant. Previously business/full profile for non-owner silently skipped ask."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _grant_active = h._grant_active
    _owner_active = h._owner_active
    _owner_token_ok = h._owner_token_ok
    try:
        if _owner_token_ok():
            return True
        try:
            _os = str(_CUR_SID_V.get() or "")
            if _owner_active(_os):
                return True
        except Exception:
            pass
        try:
            if _grant_active():
                return True
        except Exception:
            pass
        return False
    except Exception:
        return False

