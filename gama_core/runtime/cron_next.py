"""Extracted from gama_harness (_cron_next) into gama_core.runtime.cron_next; live harness context resolved at call time."""


def _cron_next(harness, expr, t0=None, max_days=400):
    """CRON_NEXT_V1: next timestamp (minute resolution) or None."""
    h = harness
    _cron_parse = h._cron_parse
    time = h.time
    _c = _cron_parse(expr)
    if not _c:
        return None
    _t = int(t0 if t0 is not None else time.time())
    _t = _t - (_t % 60) + 60          # sljedeci puni minut
    for _ in range(int(max_days) * 24 * 60):
        _lt = time.localtime(_t)
        if (_lt.tm_min in _c["mi"] and _lt.tm_hour in _c["ho"] and _lt.tm_mon in _c["mo"]):
            _dom_ok = _lt.tm_mday in _c["dm"]
            _dow_ok = ((_lt.tm_wday + 1) % 7) in _c["dw"]
            if not _c["dm_any"] and not _c["dw_any"]:
                _day_ok = _dom_ok or _dow_ok
            elif not _c["dm_any"]:
                _day_ok = _dom_ok
            elif not _c["dw_any"]:
                _day_ok = _dow_ok
            else:
                _day_ok = True
            if _day_ok:
                return _t
        _t += 60
    return None

