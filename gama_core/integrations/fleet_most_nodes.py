"""Extracted from gama_harness (gama_fleet_most_nodes); live harness context resolved at call time."""


def fleet_most_nodes(harness):
    """FLEET_MOST_SPEC_V1 (1.2.0): ucitaj FLEET/OFFLINE/ACTIVE iz gama_fleet_most.py + gama_fleet.py."""
    h = harness
    NODES = h.NODES
    _MOST_SPEC_CACHE = h._MOST_SPEC_CACHE
    _fleet_mod = h._fleet_mod
    os = h.os
    time = h.time
    now = time.time()
    if _MOST_SPEC_CACHE["active"] and (now - _MOST_SPEC_CACHE["t"]) < 60:
        return dict(_MOST_SPEC_CACHE["fleet"]), dict(_MOST_SPEC_CACHE["offline"]), dict(_MOST_SPEC_CACHE["active"])
    fleet_map, offline_map = {}, {}
    try:
        _mp = os.environ.get("GAMA_MOST_PATH", "workspace/gama_fleet_most.py")
        if os.path.isfile(_mp):
            import ast as _ast
            _tr = _ast.parse(open(_mp, encoding="utf-8", errors="replace").read())
            for _nd in _tr.body:
                if isinstance(_nd, _ast.Assign) and len(_nd.targets) == 1 and isinstance(_nd.targets[0], _ast.Name):
                    _nm = _nd.targets[0].id
                    if _nm == "FLEET":
                        fleet_map.update(_ast.literal_eval(_nd.value) or {})
                    elif _nm == "OFFLINE":
                        offline_map.update(_ast.literal_eval(_nd.value) or {})
    except Exception:
        pass
    try:
        _m = _fleet_mod()
        if _m and getattr(_m, "FLEET", None):
            for _k, _meta in (_m.FLEET or {}).items():
                if not isinstance(_meta, dict):
                    continue
                fleet_map.setdefault(_k, _meta.get("ts") or _meta.get("lan") or _meta.get("host") or _k)
                if _meta.get("offline"):
                    offline_map.setdefault(_k, _meta.get("offline_reason") or "offline")
    except Exception:
        pass
    if not fleet_map:
        for _k in NODES:
            if _k not in ("nodev2", "nodev4"):
                fleet_map[_k] = _k
        offline_map.setdefault("nodev4", "offline")
    active_map = {k: v for k, v in fleet_map.items() if k not in offline_map}
    _MOST_SPEC_CACHE["t"] = now
    _MOST_SPEC_CACHE["fleet"] = dict(fleet_map)
    _MOST_SPEC_CACHE["offline"] = dict(offline_map)
    _MOST_SPEC_CACHE["active"] = dict(active_map)
    return fleet_map, offline_map, active_map


