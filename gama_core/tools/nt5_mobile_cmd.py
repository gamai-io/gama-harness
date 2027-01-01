"""Extracted from gama_harness (_nt5_mobile_cmd) into gama_core.tools.nt5_mobile_cmd; live harness context resolved at call time."""


def _nt5_mobile_cmd(harness, node, cmd, timeout=90):
    """NATIVE_TOOLS_5_V1: direct TCP to tablet/moto/noderd HC daemon (without remote1 bridge)."""
    h = harness
    CONFIG = h.CONFIG
    _NT5_MOB_HOSTS = h._NT5_MOB_HOSTS
    _NT5_MOB_PORTS = h._NT5_MOB_PORTS
    _canon_node_name = h._canon_node_name
    _node_ts_ip = h._node_ts_ip
    json = h.json
    os = h.os
    time = h.time
    _n = _canon_node_name(node or "tablet")
    _port = int(_NT5_MOB_PORTS.get(_n, 7100))
    _ip = _node_ts_ip(_n) or _NT5_MOB_HOSTS.get(_n, "")
    if not _ip:
        return {"ok": False, "err": "unknown node: %s" % _n}
    import socket as _sk
    _t0 = time.time()
    _s = None
    try:
        _s = _sk.create_connection((_ip, _port), timeout=5)
        _s.settimeout(max(10, min(120, int(timeout))))
        _pl = {"cmd": cmd, "tok": str(os.environ.get("GAMA_HC_TOKEN") or CONFIG.get("hc_tok") or "")}
        _s.sendall((json.dumps(_pl, ensure_ascii=False) + "\n").encode("utf-8"))
        _buf = b""
        while b"\n" not in _buf:
            _ch = _s.recv(262144)
            if not _ch:
                break
            _buf += _ch
            if len(_buf) > 16 * 1024 * 1024:
                break
    except Exception as _e:
        return {"ok": False, "err": "veza %s:%s: %s" % (_ip, _port, str(_e)[:120]), "node": _n}
    finally:
        try:
            if _s is not None:
                _s.close()
        except Exception:
            pass
    _ms = int((time.time() - _t0) * 1000)
    try:
        _r = json.loads(_buf.split(b"\n", 1)[0].decode("utf-8", "replace"))
    except Exception:
        return {"ok": False, "err": "invalid response %s" % _n, "ms": _ms, "node": _n}
    if not isinstance(_r, dict):
        return {"ok": False, "err": "invalid response %s" % _n, "ms": _ms, "node": _n}
    _r["ms"] = _ms
    _r["node"] = _n
    return _r

