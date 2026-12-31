"""Extracted from gama_harness (gama_direct_hc_node); live harness context resolved at call time."""


def direct_hc_node(harness, node, hccmd, timeout=120):
    """Direct TCP :7100 to the node (without the remote1 bridge). Return dict or None (then fall back to the bridge)."""
    h = harness
    CONFIG = h.CONFIG
    _DIRECT_BAD = h._DIRECT_BAD
    _node_ts_ip = h._node_ts_ip
    json = h.json
    os = h.os
    time = h.time
    if str(os.environ.get("GAMA_DIRECT_TCP", "1")).lower() in ("0", "false", "off", "no"):
        return None
    if _DIRECT_BAD.get(node, 0) > time.time():
        return None
    ip = _node_ts_ip(node)
    if not ip:
        return None
    import socket as _sk
    try:
        _HC_PORT = {"workstation": 7100, "nodeb": 7100, "kuca": 7100, "kuća": 7100, "rnt": 7100,
                    "server": 7130, "remote1": 7100, "nodel3": 7100, "localnode": 7100,
                    "vast": 7100, "tablet": 7102, "noderd": 7104, "moto": 7100,
                    "gcp": 7100, "nodev2": 7110, "nodev4": 7100,
                    "nodecc": 7101, "nodecs": 7102, "nodelab": 7100}
        _ln = str(node or "").strip().lower()
        port = int(_HC_PORT.get(_ln, os.environ.get("GAMA_HC_DIRECT_PORT", "7100")))
        payload = {"cmd": hccmd}
        _t = str(os.environ.get("GAMA_HC_TOKEN") or CONFIG.get("hc_tok") or "")
        if _t:
            payload["tok"] = _t
        _ports = [port]
        if _ln == "nodeb" and port != 7101:
            _ports.append(7101)  # HC_nodeb_FALLBACK_V1: backup instanca
        _last = None
        _res = None
        for _pt in _ports:
            s = None
            try:
                s = _sk.create_connection((ip, _pt), timeout=min(1.5, int(timeout)))
                s.settimeout(int(timeout))
                try:
                    s.setsockopt(_sk.IPPROTO_TCP, _sk.TCP_NODELAY, 1)
                except Exception:
                    pass
                s.sendall((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
                data = b""
                while b"\n" not in data:
                    ch = s.recv(65536)
                    if not ch:
                        break
                    data += ch
                line = data.split(b"\n", 1)[0].strip()
                if not line:
                    raise ConnectionError("prazan odgovor")
                _r0 = json.loads(line.decode("utf-8", "replace"))
                if not isinstance(_r0, dict):
                    raise ConnectionError("ne-dict odgovor")
                if _r0.get("ok") is False and "refus" in str(_r0.get("err") or "").lower():
                    raise ConnectionError(str(_r0.get("err")))
                _res = _r0
            except Exception as _se:
                _last = _se
                _res = None
            finally:
                try:
                    if s is not None:
                        s.close()
                except Exception:
                    pass
            if _res is not None:
                break
        if _res is None:
            raise (_last or ConnectionError("hc failed"))
        return _res
    except Exception as e:
        _DIRECT_BAD[node] = time.time() + (600 if "refus" in str(e).lower() else 45)
        return None


