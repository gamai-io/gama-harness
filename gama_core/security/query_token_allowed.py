"""Extracted from gama_harness (_query_token_allowed) into gama_core.security.query_token_allowed; live harness context resolved at call time."""


def _query_token_allowed(harness, is_loopback, qtok=""):
    """QUERY_TOKEN_LOOPBACK_V1 (19.12.2026): ?token= from the URL (leaks into logs/history/Referer)
    is accepted ONLY from a real loopback client. Non-loopback must send X-Token/Authorization.
    Exception (default OFF): GAMA_ALLOW_ADMIN_QTOKEN=1 + admin token in the query."""
    h = harness
    _token_admin_ok = h._token_admin_ok
    os = h.os
    try:
        if not str(qtok or ""):
            return False
        if bool(is_loopback):
            return True
        if str(os.environ.get("GAMA_ALLOW_ADMIN_QTOKEN", "0")).strip().lower() in ("1", "true", "on", "yes"):
            return bool(_token_admin_ok(str(qtok)))
        return False
    except Exception:
        return False

