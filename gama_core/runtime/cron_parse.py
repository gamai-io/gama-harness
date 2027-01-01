"""Extracted from gama_harness (_cron_parse) into gama_core.runtime.cron_parse; live harness context resolved at call time."""


def _cron_parse(harness, expr):
    """CRON_PARSE_V1: 5 fields (min hour dom mon dow) -> dict of sets; None if invalid."""
    h = harness
    _cron_field = h._cron_field
    _f = str(expr or "").split()
    if len(_f) != 5:
        return None
    _mi = _cron_field(_f[0], 0, 59)
    _ho = _cron_field(_f[1], 0, 23)
    _dm = _cron_field(_f[2], 1, 31)
    _mo = _cron_field(_f[3], 1, 12)
    _dw = _cron_field(_f[4], 0, 6)
    if None in (_mi, _ho, _dm, _mo, _dw):
        return None
    return {"mi": _mi, "ho": _ho, "dm": _dm, "mo": _mo, "dw": _dw,
            "dm_any": _f[2].strip() == "*", "dw_any": _f[4].strip() == "*"}

