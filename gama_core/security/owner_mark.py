"""Extracted from gama_harness (_owner_mark) into gama_core.security.owner_mark; live harness context resolved at call time."""


def _owner_mark(harness, sid=None, loopback=False):
    h = harness
    _OWNER_LAST = h._OWNER_LAST
    _OWNER_SIDS = h._OWNER_SIDS
    _owner_token_ok = h._owner_token_ok
    time = h.time
    try:
        if _owner_token_ok():
            _OWNER_LAST["ts"] = time.time()
            _OWNER_LAST["loopback"] = bool(loopback)
            if sid:
                if len(_OWNER_SIDS) > 500:
                    _OWNER_SIDS.clear()
                _OWNER_SIDS.add(str(sid))
                _d = _OWNER_LAST.setdefault("by_sid", {})
                _d[str(sid)] = time.time()
                if len(_d) > 500:
                    for _k in sorted(_d, key=lambda k: _d[k])[:len(_d) - 500]:
                        _d.pop(_k, None)
    except Exception:
        pass

