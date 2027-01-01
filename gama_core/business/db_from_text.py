"""Extracted from gama_harness (_db_from_text) into gama_core.business.db_from_text; live harness context resolved at call time."""


def _db_from_text(harness, t):
    """DB_FROM_TEXT_V1: iz teksta prepoznaj bazu (appdb2/appdb3/appdb4/appdb)."""
    h = harness
    try:
        _tl = str(t or "").lower()
        for _d in ("appdb2", "appdb3", "appdb4", "appdb"):
            if _d in _tl:
                return _d
    except Exception:
        pass
    return "appdb"

