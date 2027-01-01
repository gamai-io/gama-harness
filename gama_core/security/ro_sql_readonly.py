"""Extracted from gama_harness (_ro_sql_readonly) into gama_core.security.ro_sql_readonly; live harness context resolved at call time."""


def _ro_sql_readonly(harness, args):
    h = harness
    _re = h._re
    try:
        _q = str((args or {}).get("query") or "").strip()
        while True:
            _q0 = _q
            _q = _re.sub(r"^\s*(--[^\n]*\n)", "", _q)
            _q = _re.sub(r"^\s*/\*.*?\*/", "", _q, flags=_re.S)
            if _q == _q0:
                break
        _u = _q.strip()[:8].upper()
        return _u.startswith("SELECT") or _u.startswith("WITH")
    except Exception:
        return False

