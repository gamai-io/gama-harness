"""Extracted from gama_harness (_ro_eligible) into gama_core.security.ro_eligible; live harness context resolved at call time."""


def _ro_eligible(harness, tc):
    h = harness
    _MUTATING = h._MUTATING
    _READONLY_ALLOW = h._READONLY_ALLOW
    _arg_gate = h._arg_gate
    _parse_args = h._parse_args
    _ro_canon = h._ro_canon
    _ro_sql_readonly = h._ro_sql_readonly
    try:
        if not isinstance(tc, dict):
            return None
        _fn = tc.get("function") or {}
        _name = _fn.get("name") or ""
        if not _name:
            return None
        _cn = _ro_canon(_name)
        if _cn not in _READONLY_ALLOW:
            return None
        if str(_name) in _MUTATING or _cn in _MUTATING:
            return None
        _args = _parse_args(_fn.get("arguments"))
        if not isinstance(_args, dict):
            _args = {}
        if _arg_gate(_name, _args):
            return None
        if _cn == "sql" and not _ro_sql_readonly(_args):
            return None
        return (_name, _args)
    except Exception:
        return None

