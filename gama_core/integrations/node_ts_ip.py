"""Extracted from gama_harness (_node_ts_ip) into gama_core.integrations.node_ts_ip; live harness context resolved at call time."""


def _node_ts_ip(harness, node):
    """DIRECT_TCP_FIRST_V1: private-net IP cvora (FLEET.ts -> hosts.json.ts -> private-net ip)."""
    h = harness
    WORKDIR = h.WORKDIR
    _folda = h._folda
    json = h.json
    os = h.os
    _n = _folda(str(node or "").strip().lower())
    if _n in ("nodecc", "nodecs"):
        return "127.0.0.1"
    if ":" in _n and _n.split(":", 1)[0].replace(".", "").isdigit():
        return _n.split(":", 1)[0]
    try:
        import importlib.util as _ilu
        _sp = _ilu.spec_from_file_location("gama_fleet_x", os.path.join(WORKDIR, "gama_fleet.py"))
        _m = _ilu.module_from_spec(_sp); _sp.loader.exec_module(_m)
        _e = (_m.FLEET or {}).get(_n) or {}
        _ip = str(_e.get("ts") or "").strip()
        if _ip:
            return _ip.split(":", 1)[0]
    except Exception:
        pass
    try:
        d = json.load(open(os.path.join(WORKDIR, "hosts.json"), encoding="utf-8")) or {}
        _e = d.get(_n) or d.get(str(node).strip().lower()) or {}
        _ip = str(_e.get("ts") or "").strip()
        if _ip:
            return _ip.split(":", 1)[0]
        _h = str(_e.get("host") or "").strip()
        if _h:  # 3) hostname -> private-net IP
            try:
                import subprocess as _s2
                _o = _s2.run(["private-net", "ip", "-4", _h], capture_output=True, text=True, timeout=6).stdout.strip()
                if _o:
                    return _o.splitlines()[0].strip()
            except Exception:
                pass
    except Exception:
        pass
    return ""

