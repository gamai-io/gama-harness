"""Extracted from gama_harness (_approvals_prune) into gama_core.security.approvals_prune; live harness context resolved at call time."""


def _approvals_prune(harness, _d, _now=None):
    h = harness
    _approvals_max = h._approvals_max
    time = h.time
    _now = int(_now or time.time())
    _items = _d.get("items") if isinstance(_d.get("items"), dict) else {}
    for _k in list(_items):
        _it = _items.get(_k)
        if not isinstance(_it, dict):
            _items.pop(_k, None)
            continue
        _exp = int(_it.get("expires") or 0)
        if bool(_it.get("used")):
            if _now - int(_it.get("used_ts") or 0) > 3600:
                _items.pop(_k, None)
        elif _exp and _exp <= _now:
            _items.pop(_k, None)
    _mx = _approvals_max()
    if len(_items) > _mx:
        _old = sorted(_items.values(), key=lambda x: int((x or {}).get("ts") or 0))
        for _it in _old[:max(0, len(_items) - _mx)]:
            _items.pop((_it or {}).get("id"), None)
    return {"version": 1, "items": _items}

