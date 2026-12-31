"""Extracted from gama_harness (gama_cache_prefix_reorder); live harness context resolved at call time."""


def cache_prefix_reorder(harness, messages):
    """CACHE_PREFIX_STABLE_V1: keep [system0 + history] stable; move injected dynamic system blocks
    from index 1.. to immediately before the final user message so provider prefix caching can hit."""
    h = harness
    try:
        if not isinstance(messages, list) or len(messages) < 4:
            return messages
        _lastu = -1
        for _i in range(len(messages) - 1, -1, -1):
            _m = messages[_i]
            if isinstance(_m, dict) and str(_m.get("role") or "") == "user":
                _lastu = _i
                break
        if _lastu <= 1:
            return messages
        _dyn = []
        _out = []
        for _i, _m in enumerate(messages):
            if _i == 0:
                _out.append(_m)
                continue
            if _i < _lastu and isinstance(_m, dict) and str(_m.get("role") or "") == "system":
                _dyn.append(_m)
            else:
                _out.append(_m)
        if not _dyn:
            return messages
        _lastu2 = -1
        for _i in range(len(_out) - 1, -1, -1):
            _m = _out[_i]
            if isinstance(_m, dict) and str(_m.get("role") or "") == "user":
                _lastu2 = _i
                break
        if _lastu2 < 0:
            _out.extend(_dyn)
        else:
            _out[_lastu2:_lastu2] = _dyn
        return _out
    except Exception:
        return messages


