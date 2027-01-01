"""Extracted from gama_harness (_nt3_code_static_check) into gama_core.tools.nt3_code_static_check; live harness context resolved at call time."""


def _nt3_code_static_check(harness, src):
    """NATIVE_TOOLS_3_V1: AST guard (imports/processes/network). Not a sandbox wall — additional layer."""
    h = harness
    _NT3_CODE_BAN_ATTR = h._NT3_CODE_BAN_ATTR
    _NT3_CODE_BAN_CALL = h._NT3_CODE_BAN_CALL
    _NT3_CODE_BAN_MOD = h._NT3_CODE_BAN_MOD
    import ast as _ast
    try:
        _tree = _ast.parse(src)
    except SyntaxError as _se:
        return "syntax error linija %s: %s" % (_se.lineno, _se.msg[:120])
    for _n in _ast.walk(_tree):
        if isinstance(_n, _ast.Import):
            for _a in _n.names:
                _m = str(_a.name or "").split(".")[0]
                if _m in _NT3_CODE_BAN_MOD:
                    return "zabranjen import '%s' (linija %s)" % (_m, getattr(_n, "lineno", "?"))
        elif isinstance(_n, _ast.ImportFrom):
            _m = str(_n.module or "").split(".")[0]
            if _m in _NT3_CODE_BAN_MOD:
                return "zabranjen import '%s' (linija %s)" % (_m, getattr(_n, "lineno", "?"))
        elif isinstance(_n, _ast.Call):
            _f = _n.func
            if isinstance(_f, _ast.Name) and str(_f.id) in _NT3_CODE_BAN_CALL:
                return "zabranjen poziv '%s()' (linija %s)" % (_f.id, getattr(_n, "lineno", "?"))
            if isinstance(_f, _ast.Attribute):
                _base = ""
                if isinstance(_f.value, _ast.Name):
                    _base = str(_f.value.id)
                _full = ("%s.%s" % (_base, _f.attr)) if _base else ""
                if _full in _NT3_CODE_BAN_ATTR:
                    return "zabranjen poziv '%s()' (linija %s)" % (_full, getattr(_n, "lineno", "?"))
    return ""

