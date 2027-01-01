"""Extracted from gama_harness (hc) into gama_core.integrations.hc; live harness context resolved at call time."""


def hc(harness, cmd, timeout=30):
    h = harness
    CONFIG = h.CONFIG
    HC_LOCK = h.HC_LOCK
    _HC_POOL_ON = h._HC_POOL_ON
    _NULL_LOCK = h._NULL_LOCK
    _hc_conn = h._hc_conn
    _hc_drop = h._hc_drop
    json = h.json
    os = h.os
    socket = h.socket
    time = h.time
    if cmd is None:
        return {"ok": False, "err": "empty command"}
    cmd = str(cmd)
    host = CONFIG.get("hc_host", "127.0.0.1")
    port = int(CONFIG.get("hc_port", 7100))  # HC_PORT_DEFAULT_V1 (daemon listens on 7100; 7120 was dead)
    last = None
    _ro_cmd = str(cmd).strip().lower().startswith(("shot_", "screenshot", "who", "size", "windows", "ocr"))
    with (HC_LOCK if (_HC_POOL_ON and not _ro_cmd) else _NULL_LOCK):
        for attempt in range(2):
            data = b""
            try:
                s = _hc_conn(host, port, timeout) if _HC_POOL_ON else socket.create_connection((host, port), timeout=min(5, int(timeout)))
                s.settimeout(int(timeout))
                _pl = {"cmd": cmd}
                _tk = CONFIG.get("hc_tok") or os.environ.get("GAMA_HC_TOKEN") or os.environ.get("GAMA_HARNESS_TOKEN")
                if _tk:
                    _pl["tok"] = _tk
                s.sendall((json.dumps(_pl, ensure_ascii=False) + "\n").encode("utf-8"))
                while b"\n" not in data:
                    chunk = s.recv(65536)
                    if not chunk:
                        raise ConnectionError("HC closed")
                    data += chunk
                line = data.split(b"\n", 1)[0].strip()
                if not line:
                    last = "prazan odgovor HC"
                    continue
                try:
                    res = json.loads(line.decode("utf-8", "replace"))
                    return res if isinstance(res, dict) else {"ok": True, "value": res}
                except Exception:
                    return {"ok": True, "raw": line.decode("utf-8", "replace")}
            except Exception as e:
                last = str(e)
                _hc_drop(host, port)
                time.sleep(0.3)
    return {"ok": False, "err": "HC error: %s" % last}

