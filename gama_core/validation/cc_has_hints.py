"""Extracted from gama_harness (_cc_has_hints) into gama_core.validation.cc_has_hints; live harness context resolved at call time."""


def _cc_has_hints(harness, node):
    h = harness
    if getattr(node, "returns", None) is not None:
        return True
    _a = node.args
    for _x in list(_a.args) + list(_a.posonlyargs) + list(_a.kwonlyargs):
        if getattr(_x, "annotation", None) is not None:
            return True
    return bool(_a.vararg and _a.vararg.annotation is not None) or bool(_a.kwarg and _a.kwarg.annotation is not None)

