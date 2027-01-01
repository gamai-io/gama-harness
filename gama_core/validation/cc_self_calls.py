"""Extracted from gama_harness (_cc_self_calls) into gama_core.validation.cc_self_calls; live harness context resolved at call time."""


def _cc_self_calls(harness, node, name):
    h = harness
    import ast as _ast
    for _x in _ast.walk(node):
        if isinstance(_x, _ast.Call):
            _f = _x.func
            if isinstance(_f, _ast.Name) and _f.id == name:
                return True
            if isinstance(_f, _ast.Attribute) and _f.attr == name:
                return True
    return False

