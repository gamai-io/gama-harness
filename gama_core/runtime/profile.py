"""Extracted from gama_harness (_profile) into gama_core.runtime.profile; live harness context resolved at call time."""


def _profile(harness):
    h = harness
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _PROFILE_V = h._PROFILE_V
    _external_profile = h._external_profile
    _grant_active = h._grant_active
    _is_owner_token = h._is_owner_token
    _owner_token_ok = h._owner_token_ok
    _profile_default = h._profile_default
    _token_admin_ok = h._token_admin_ok
    try:
        # PRODUCT_EXTERNAL_V1: standalone/product mode is always a clean general profile.
        if _external_profile():
            return "general"
        if _grant_active():
            return "full"
        # SUPERADMIN_TOKEN_FULL_V1 (20.12.2026): admin/owner token is the full profile also on web-* sid
        try:
            if _owner_token_ok() or _token_admin_ok() or _is_owner_token(_CUR_TOKEN_V.get()):
                return "full"
        except Exception:
            pass
        return getattr(_PROFILE_V, "val", None) or _profile_default()
    except Exception:
        return "general"

