"""Extracted from gama_harness (_harbor_bridge_register) into gama_core.mcp.harbor_bridge_register; live harness context resolved at call time."""


def _harbor_bridge_register(harness, sid, url):
    """LRU-safe registration of bridge URL per sid (don't delete active sessions)."""
    h = harness
    _HARBOR_BRIDGE_BY_SID = h._HARBOR_BRIDGE_BY_SID
    _HARBOR_BRIDGE_LOCK = h._HARBOR_BRIDGE_LOCK
    _HARBOR_BRIDGE_MAX = h._HARBOR_BRIDGE_MAX
    _HARBOR_BRIDGE_TS = h._HARBOR_BRIDGE_TS
    _HARBOR_BRIDGE_TTL_S = h._HARBOR_BRIDGE_TTL_S
    time = h.time
    try:
        _s = str(sid or "")
        _u = str(url or "").strip()
        if not _s or not _u:
            return
        _now = time.time()
        with _HARBOR_BRIDGE_LOCK:
            for _k in [k for k, _ts in list(_HARBOR_BRIDGE_TS.items())
                       if (_now - float(_ts or 0)) > _HARBOR_BRIDGE_TTL_S and k != _s]:
                _HARBOR_BRIDGE_BY_SID.pop(_k, None)
                _HARBOR_BRIDGE_TS.pop(_k, None)
            while len(_HARBOR_BRIDGE_BY_SID) >= _HARBOR_BRIDGE_MAX:
                _old = next((k for k in _HARBOR_BRIDGE_BY_SID.keys() if k != _s), None)
                if _old is None:
                    break
                _HARBOR_BRIDGE_BY_SID.pop(_old, None)
                _HARBOR_BRIDGE_TS.pop(_old, None)
            _HARBOR_BRIDGE_BY_SID[_s] = _u
            _HARBOR_BRIDGE_TS[_s] = _now
    except Exception:
        pass

