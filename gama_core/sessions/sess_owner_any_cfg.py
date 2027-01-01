"""Extracted from gama_harness (_sess_owner_any_cfg) into gama_core.sessions.sess_owner_any_cfg; live harness context resolved at call time."""


def _sess_owner_any_cfg(harness, sid, client_token):
    """P1-01 (fixed 2026-11-11): only the CLIENT's master token can be a co-owner;
    the master token must NOT be used to access other sessions."""
    h = harness
    CONFIG = h.CONFIG
    _t = str(client_token or "")
    if not _t:
        return False
    if _t == str(CONFIG.get("token") or "") or _t == str(CONFIG.get("token_old") or ""):
        return True
    return False

