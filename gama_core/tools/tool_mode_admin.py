"""Extracted from gama_harness (_tool_mode_admin) into gama_core.tools.tool_mode_admin; live harness context resolved at call time."""


def _tool_mode_admin(harness, tok=None):
    h = harness
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _external_profile = h._external_profile
    _is_owner_token = h._is_owner_token
    _owner_token_ok = h._owner_token_ok
    _token_admin_ok = h._token_admin_ok
    try:
        if _external_profile():
            return False  # public build: only the 3 public modes; hidden modes never unlockable
        t = str(tok if tok is not None else (_CUR_TOKEN_V.get() or ""))
        if not t:
            return False
        return bool(_owner_token_ok(t) or _token_admin_ok(t) or _is_owner_token(t))
    except Exception:
        return False

