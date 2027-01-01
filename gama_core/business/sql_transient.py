"""Extracted from gama_harness (_sql_transient) into gama_core.business.sql_transient; live harness context resolved at call time."""


def _sql_transient(harness, res):
    """SQL_RETRY_V1: only TRANSIENT errors are retried (timeout/connection/deadlock).
    Syntax error, nonexistent object/column and SQL guard are NEVER retried."""
    h = harness
    if res is None:
        return True
    if not isinstance(res, dict) or res.get("ok") is True:
        return False
    _e = str(res.get("err") or "").lower()
    if ("sql odbijen" in _e) or ("invalid column" in _e) or ("invalid object" in _e) or res.get("hint"):
        return False
    return any(k in _e for k in ("timeout", "timed out", "connection", "deadlock", "login timeout", "server nedostupan"))

