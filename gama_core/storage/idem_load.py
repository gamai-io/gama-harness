"""Extracted from gama_harness (_idem_load) into gama_core.storage.idem_load; live harness context resolved at call time."""


def _idem_load(harness, sid):
    h = harness
    _idem_path = h._idem_path
    json = h.json
    os = h.os
    _p = _idem_path(sid)
    if not _p or not os.path.isfile(_p) or os.path.islink(_p):
        return {}
    try:
        with open(_p, "r", encoding="utf-8", errors="replace") as _f:
            _d = json.load(_f)
        return _d if isinstance(_d, dict) else {}
    except Exception:
        return {}

