"""Extracted from gama_harness (_sql_intent) into gama_core.business.sql_intent; live harness context resolved at call time."""


def _sql_intent(harness, text):
    """CODE_PROFILE_V1: SQL/database is triggered in code/general profile ONLY when the text explicitly asks for database/SQL."""
    h = harness
    _re = h._re
    try:
        t = str(text or "").lower()
    except Exception:
        return False
    return bool(_re.search(r"\b(sql|tsql|mssql|baza|bazu|bazi|baze|appdb|appdb2|appdb3|appdb4|select|upit|query)\b", t))

