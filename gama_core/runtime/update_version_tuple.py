"""Extracted from gama_harness (_update_version_tuple) into gama_core.runtime.update_version_tuple; live harness context resolved at call time."""


def _update_version_tuple(harness, v):
    h = harness
    _re = h._re
    try:
        _s = str(v or "").strip().lstrip("vV")
        _p = _re.findall(r"\d+", _s)
        return tuple(int(x) for x in _p[:4]) if _p else (0,)
    except Exception:
        return (0,)

