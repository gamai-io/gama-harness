"""Extracted from gama_harness (_oidc_token_ok) into gama_core.security.oidc_token_ok; live harness context resolved at call time."""


def _oidc_token_ok(harness, tok, scope="read"):
    """OIDC_VERIFY_FALLBACK_V1: JWT bearer verification via gama_rbac (HS256/RS256).
    Active only when GAMA_OIDC_ISSUER and GAMA_OIDC_AUDIENCE are set; fail-closed."""
    h = harness
    os = h.os
    try:
        if not os.environ.get("GAMA_OIDC_ISSUER") or not os.environ.get("GAMA_OIDC_AUDIENCE"):
            return False
        _t = str(tok or "").strip()
        if _t.count(".") != 2:
            return False
        import gama_rbac as _grb
        _vr = _grb.verify_bearer_jwt(_t)
        if not isinstance(_vr, dict) or not _vr.get("ok"):
            return False
        _sc = {str(x).lower() for x in (_vr.get("scopes") or [])}
        _need = str(scope or "read").lower()
        return ("admin" in _sc) or (_need in _sc)
    except Exception:
        return False

