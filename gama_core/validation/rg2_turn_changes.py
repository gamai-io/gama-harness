"""Extracted from gama_harness (_rg2_turn_changes) into gama_core.validation.rg2_turn_changes; live harness context resolved at call time."""


def _rg2_turn_changes(harness, rid=None):
    """Code files changed in this request (changes manifest, request_id)."""
    h = harness
    _ct_index_load = h._ct_index_load
    _ct_req_get = h._ct_req_get
    _rg2_is_code = h._rg2_is_code
    _rid = str(rid if rid is not None else (_ct_req_get() or ""))
    _files, _seen = [], set()
    try:
        _items = _ct_index_load()
    except Exception:
        _items = []
    for _it in _items:
        if not isinstance(_it, dict):
            continue
        if _rid and str(_it.get("request_id") or "") != _rid:
            continue
        for _f in (_it.get("files") or []):
            if not isinstance(_f, dict):
                continue
            _p = str(_f.get("path") or "")
            if not _p or _p in _seen or not _rg2_is_code(_p):
                continue
            if not _f.get("after_path"):
                continue
            if _f.get("before_sha") == _f.get("after_sha"):
                continue
            _seen.add(_p)
            _files.append({"path": _p, "before_path": _f.get("before_path"),
                           "after_path": _f.get("after_path"), "existed": bool(_f.get("existed"))})
    return _files

