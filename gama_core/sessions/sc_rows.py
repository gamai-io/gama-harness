"""Extracted from gama_harness (_sc_rows) into gama_core.sessions.sc_rows; live harness context resolved at call time."""


def _sc_rows(harness, res):
    h = harness
    if not isinstance(res, dict) or res.get("ok") is False:
        return None
    _r = res.get("result") if isinstance(res.get("result"), dict) else res
    _rows = _r.get("rows") if isinstance(_r, dict) else None
    if _rows is None:
        _rows = res.get("rows")
    return _rows if isinstance(_rows, list) else None

