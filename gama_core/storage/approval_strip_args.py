"""Extracted from gama_harness (_approval_strip_args) into gama_core.storage.approval_strip_args; live harness context resolved at call time."""


def _approval_strip_args(harness, a):
    h = harness
    _APPROVAL_FIELD = h._APPROVAL_FIELD
    try:
        if isinstance(a, dict) and _APPROVAL_FIELD in a:
            return {k: v for k, v in a.items() if k != _APPROVAL_FIELD}
    except Exception:
        pass
    return a

