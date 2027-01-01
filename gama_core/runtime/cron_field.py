"""Extracted from gama_harness (_cron_field) into gama_core.runtime.cron_field; live harness context resolved at call time."""


def _cron_field(harness, spec, lo, hi):
    """CRON_FIELD_V1: '*' | 'a' | 'a-b' | '*/n' | 'a-b/n' | liste 'a,b' -> set vrijednosti."""
    h = harness
    _vals = set()
    for _part in str(spec or "").split(","):
        _p = _part.strip()
        if not _p:
            continue
        _step = 1
        if "/" in _p:
            _p, _st = _p.split("/", 1)
            try:
                _step = max(1, int(_st))
            except Exception:
                return None
        if _p == "*":
            _a, _b = lo, hi
        elif "-" in _p:
            _x, _y = _p.split("-", 1)
            try:
                _a, _b = int(_x), int(_y)
            except Exception:
                return None
        else:
            try:
                _a = _b = int(_p)
            except Exception:
                return None
        if _a < lo or _b > hi or _a > _b:
            return None
        _vals.update(range(_a, _b + 1, _step))
    return _vals or None

