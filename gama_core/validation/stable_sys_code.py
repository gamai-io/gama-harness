"""Extracted from gama_harness (_stable_sys_code) into gama_core.validation.stable_sys_code; live harness context resolved at call time."""


def _stable_sys_code(harness, s):
    h = harness
    _SYS_VOLATILE_RE = h._SYS_VOLATILE_RE
    _t = str(s or "")
    try:
        _c = _SYS_VOLATILE_RE.sub("", _t)
        return _c if _c.strip() else _t
    except Exception:
        return _t

